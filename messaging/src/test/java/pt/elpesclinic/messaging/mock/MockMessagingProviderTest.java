package pt.elpesclinic.messaging.mock;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.domain.SendTextCommand;

final class MockMessagingProviderTest {
    private static final Instant FROZEN_NOW = Instant.parse("2026-09-24T10:15:30Z");
    private static final Clock FROZEN_CLOCK = Clock.fixed(FROZEN_NOW, ZoneOffset.UTC);
    private static final ProviderNamespace NAMESPACE =
            new ProviderNamespace("mock", MessagingChannel.WHATSAPP, "connection-fictional-001");

    @Test
    void repeatedSendWithTheSameIdempotencyKeyReusesOneMessageAndProviderResult() {
        var provider = providerWithOutcomes(
                SendOutcome.accepted("provider-message-fictional-001"));
        var command = command("Mensagem fictícia confirmada.", "idempotency-fictional-001");

        var first = provider.sendText(command);
        var firstMessage = provider.messages().getFirst();
        var repeated = provider.sendText(command);

        assertEquals(first, repeated, "the normalized provider result must be reused");
        assertEquals(
                firstMessage,
                provider.messages().getFirst(),
                "the normalized message must be reused");
        assertEquals(1, provider.providerSendAttempts());
        assertEquals(1, provider.messages().size());
        assertEquals(1, provider.sendResults().size());
        assertEquals(Message.Direction.OUTBOUND, firstMessage.direction());
        assertEquals(Message.Status.ACCEPTED, firstMessage.status());
        assertEquals(command.text(), firstMessage.content());
        assertEquals(NAMESPACE, firstMessage.namespace());
    }

    @Test
    void repeatedIdempotencyKeyWithDifferentTextConflictsWithoutAnotherSend() {
        var provider = providerWithOutcomes(
                SendOutcome.accepted("provider-message-fictional-002"));
        var firstCommand = command("Primeira mensagem fictícia.", "idempotency-fictional-002");
        var conflictingCommand = command(
                "Texto fictício diferente.", "idempotency-fictional-002");

        var accepted = provider.sendText(firstCommand);
        var conflict = provider.sendText(conflictingCommand);

        assertEquals(SendOutcome.Disposition.ACCEPTED, accepted.disposition());
        assertEquals(SendOutcome.Disposition.REJECTED, conflict.disposition());
        assertEquals("IDEMPOTENCY_CONFLICT", conflict.code());
        assertEquals(1, provider.providerSendAttempts());
        assertEquals(1, provider.messages().size());
        assertEquals(1, provider.sendResults().size());
        assertEquals(firstCommand.text(), provider.messages().getFirst().content());
    }

    @Test
    void outcomesAndLaterEventsStayMonotonicWithoutResendingUnknownsOrDuplicatingSelfEchoes() {
        var acceptedOutcome = SendOutcome.accepted("provider-message-fictional-101");
        var rejectedOutcome = SendOutcome.rejected("MOCK_PROVIDER_REJECTED");
        var timeoutOutcome = SendOutcome.unknown("MOCK_PROVIDER_TIMEOUT");
        var provider = providerWithOutcomes(acceptedOutcome, rejectedOutcome, timeoutOutcome);
        var acceptedCommand = command("Mensagem fictícia aceite.", "idempotency-fictional-101");
        var rejectedCommand = command("Mensagem fictícia rejeitada.", "idempotency-fictional-102");
        var timeoutCommand = command("Mensagem fictícia ambígua.", "idempotency-fictional-103");

        var accepted = provider.sendText(acceptedCommand);
        var rejected = provider.sendText(rejectedCommand);
        var timedOut = provider.sendText(timeoutCommand);
        var repeatedTimeout = provider.sendText(timeoutCommand);

        assertEquals(SendOutcome.Disposition.ACCEPTED, accepted.disposition());
        assertEquals(SendOutcome.Disposition.REJECTED, rejected.disposition());
        assertEquals(SendOutcome.Disposition.UNKNOWN, timedOut.disposition());
        assertEquals(timedOut, repeatedTimeout, "an ambiguous send must not be retried blindly");
        assertEquals(3, provider.providerSendAttempts());
        assertEquals(Message.Status.ACCEPTED, provider.messages().get(0).status());
        assertEquals(Message.Status.FAILED, provider.messages().get(1).status());
        assertEquals(Message.Status.UNKNOWN, provider.messages().get(2).status());

        provider.applyStatusEvent(
                "provider-message-fictional-101",
                Message.Status.SENT,
                Instant.parse("2026-09-24T10:16:00Z"));
        provider.applyStatusEvent(
                "provider-message-fictional-101",
                Message.Status.DELIVERED,
                Instant.parse("2026-09-24T10:17:00Z"));
        provider.applyStatusEvent(
                "provider-message-fictional-101",
                Message.Status.SENT,
                Instant.parse("2026-09-24T10:18:00Z"));
        provider.applyStatusEvent(
                "provider-message-fictional-101",
                Message.Status.FAILED,
                Instant.parse("2026-09-24T10:19:00Z"));

        var delivered = provider.findByProviderMessageId("provider-message-fictional-101")
                .orElseThrow();
        assertEquals(Message.Status.DELIVERED, delivered.status());

        provider.applyStatusEvent(
                "provider-message-fictional-101",
                Message.Status.READ,
                Instant.parse("2026-09-24T10:20:00Z"));
        var read = provider.findByProviderMessageId("provider-message-fictional-101")
                .orElseThrow();
        assertEquals(Message.Status.READ, read.status());

        int messagesBeforeEcho = provider.messages().size();
        var selfEcho = MockInboundEvent.selfEchoText(
                "provider-event-fictional-echo-101",
                "provider-message-fictional-101",
                "participant-fictional-business",
                "conversation-fictional-101",
                acceptedCommand.text(),
                Instant.parse("2026-09-24T10:16:01Z"));

        var echoResult = provider.receive(selfEcho);

        assertEquals(read, echoResult);
        assertEquals(messagesBeforeEcho, provider.messages().size());
        assertEquals(
                1,
                provider.messages().stream()
                        .filter(message -> message.providerMessageReference() != null)
                        .filter(message -> "provider-message-fictional-101"
                                .equals(message.providerMessageReference().externalId()))
                        .count());
    }

    @Test
    void ambiguousOutcomeCanLaterResolveToFailureWithoutAnotherSend() {
        var ambiguousWithProviderId = new SendOutcome(
                SendOutcome.Disposition.UNKNOWN,
                "MOCK_PROVIDER_TIMEOUT",
                "provider-message-fictional-151",
                Message.Status.UNKNOWN);
        var provider = providerWithOutcomes(ambiguousWithProviderId);
        var command = command("Mensagem fictícia ambígua.", "idempotency-fictional-151");

        var first = provider.sendText(command);
        var repeated = provider.sendText(command);
        var applied = provider.applyStatusEvent(
                "provider-message-fictional-151",
                Message.Status.FAILED,
                Instant.parse("2026-09-24T10:21:00Z"));

        assertEquals(first, repeated);
        assertEquals(1, provider.providerSendAttempts());
        assertEquals(true, applied);
        assertEquals(
                Message.Status.FAILED,
                provider.findByProviderMessageId("provider-message-fictional-151")
                        .orElseThrow()
                        .status());
    }

    @Test
    void inboundInjectionTextStaysInertAndUnsupportedContentUsesASafePlaceholder() {
        var provider = providerWithOutcomes();
        var injectionShapedText =
                "<img src=x onerror=alert('fictional')>; DROP TABLE messages; ${7 * 7}";
        var textEvent = MockInboundEvent.text(
                "provider-event-fictional-201",
                "provider-message-fictional-201",
                "participant-fictional-201",
                "conversation-fictional-201",
                injectionShapedText,
                Instant.parse("2026-09-24T10:14:00Z"));
        var unsupportedEvent = MockInboundEvent.unsupported(
                "provider-event-fictional-202",
                "provider-message-fictional-202",
                "participant-fictional-202",
                "conversation-fictional-202",
                "raw-binary-metadata-fictional-202",
                Instant.parse("2026-09-24T10:14:30Z"));

        var text = provider.receive(textEvent);
        var unsupported = provider.receive(unsupportedEvent);

        assertEquals(Message.Type.TEXT, text.type());
        assertEquals(injectionShapedText, text.content());
        assertEquals(Message.Status.RECEIVED, text.status());
        assertEquals(FROZEN_NOW, text.serverReceivedAt());
        assertEquals(Message.Type.UNSUPPORTED, unsupported.type());
        assertEquals("Conteúdo não suportado.", unsupported.content());
        assertFalse(unsupported.content().contains(unsupportedEvent.content()));
        assertEquals(Message.Status.RECEIVED, unsupported.status());
        assertEquals(FROZEN_NOW, unsupported.serverReceivedAt());
        assertEquals(2, provider.messages().size());
        assertEquals(text, provider.messages().get(0));
        assertEquals(unsupported, provider.messages().get(1));
    }

    private static MockMessagingProvider providerWithOutcomes(SendOutcome... outcomes) {
        var provider = new MockMessagingProvider(NAMESPACE, FROZEN_CLOCK);
        for (var outcome : outcomes) {
            provider.enqueueSendOutcome(outcome);
        }
        return provider;
    }

    private static SendTextCommand command(String text, String idempotencyKey) {
        return new SendTextCommand(
                NAMESPACE.connectionId(),
                "conversation-fictional-001",
                "participant-fictional-001",
                text,
                idempotencyKey);
    }
}
