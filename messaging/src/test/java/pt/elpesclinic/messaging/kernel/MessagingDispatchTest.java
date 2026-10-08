package pt.elpesclinic.messaging.kernel;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.domain.SendTextCommand;
import pt.elpesclinic.messaging.port.MessagingProvider;

class MessagingDispatchTest {

    @Test
    void unsupportedCapabilityReturnsStableResultBeforeProviderInvocation() {
        var provider = new RecordingProvider("meta", MessagingChannel.WHATSAPP, SendOutcome.unknown("unused"));
        var connection = new ChannelConnection(
                "connection-alpha", "meta", MessagingChannel.WHATSAPP, Set.of());
        var service = new MessagingCommandService(new ProviderRegistry(List.of(provider)));

        var result = service.sendText(
                connection,
                new SendTextCommand(
                        connection.id(),
                        "conversation-fictional",
                        "participant-fictional",
                        "Fictional text",
                        "idempotency-17"));

        assertEquals(SendOutcome.unsupported(MessagingCapability.TEXT), result);
        assertEquals("UNSUPPORTED_CAPABILITY", result.code());
        assertEquals(0, provider.sendInvocations());
    }

    @Test
    void providerResolutionFailsClosedForZeroOrMultipleServerSideMatches() {
        var connection = new ChannelConnection(
                "connection-alpha",
                "meta",
                MessagingChannel.WHATSAPP,
                Set.of(MessagingCapability.TEXT));
        var clientCommand = new SendTextCommand(
                connection.id(),
                "conversation-fictional",
                "participant-fictional",
                "Fictional text",
                "idempotency-17");
        var clientPreferredProvider =
                new RecordingProvider("client-choice", MessagingChannel.WHATSAPP, SendOutcome.accepted("ignored"));

        var zeroMatches = new MessagingCommandService(
                new ProviderRegistry(List.of(clientPreferredProvider)));
        var missing = assertThrows(
                ProviderResolutionException.class,
                () -> zeroMatches.sendText(connection, clientCommand));

        assertEquals(ProviderResolutionException.Reason.NO_MATCH, missing.reason());
        assertEquals(0, clientPreferredProvider.sendInvocations());

        var firstMatch =
                new RecordingProvider("meta", MessagingChannel.WHATSAPP, SendOutcome.accepted("provider-message-1"));
        var secondMatch =
                new RecordingProvider("meta", MessagingChannel.WHATSAPP, SendOutcome.accepted("provider-message-2"));
        var multipleMatches = new MessagingCommandService(
                new ProviderRegistry(List.of(firstMatch, secondMatch)));
        var ambiguous = assertThrows(
                ProviderResolutionException.class,
                () -> multipleMatches.sendText(connection, clientCommand));

        assertEquals(ProviderResolutionException.Reason.MULTIPLE_MATCHES, ambiguous.reason());
        assertEquals(0, firstMatch.sendInvocations());
        assertEquals(0, secondMatch.sendInvocations());
    }

    @Test
    void providerResponsesNormalizeToAcceptedRejectedOrUnknownAndNeverDelivered() {
        assertHonestOutcome(
                SendOutcome.accepted("provider-message-accepted"),
                SendOutcome.Disposition.ACCEPTED,
                Message.Status.ACCEPTED);
        assertHonestOutcome(
                SendOutcome.rejected("PROVIDER_REJECTED"),
                SendOutcome.Disposition.REJECTED,
                Message.Status.FAILED);
        assertHonestOutcome(
                SendOutcome.unknown("PROVIDER_TIMEOUT"),
                SendOutcome.Disposition.UNKNOWN,
                Message.Status.UNKNOWN);
    }

    @Test
    void rejectsContradictoryProviderDispositionAndMessageStatus() {
        assertThrows(
                IllegalArgumentException.class,
                () -> new SendOutcome(
                        SendOutcome.Disposition.UNKNOWN,
                        "PROVIDER_TIMEOUT",
                        null,
                        Message.Status.SENT));
        assertThrows(
                IllegalArgumentException.class,
                () -> new SendOutcome(
                        SendOutcome.Disposition.REJECTED,
                        "PROVIDER_REJECTED",
                        null,
                        Message.Status.ACCEPTED));
        assertThrows(
                IllegalArgumentException.class,
                () -> new SendOutcome(
                        SendOutcome.Disposition.ACCEPTED,
                        "PROVIDER_ACCEPTED",
                        "provider-message-1",
                        Message.Status.SENT));
    }

    private static void assertHonestOutcome(
            SendOutcome providerOutcome,
            SendOutcome.Disposition expectedDisposition,
            Message.Status expectedMessageStatus) {
        var provider = new RecordingProvider("meta", MessagingChannel.WHATSAPP, providerOutcome);
        var connection = new ChannelConnection(
                "connection-alpha",
                "meta",
                MessagingChannel.WHATSAPP,
                Set.of(MessagingCapability.TEXT));
        var service = new MessagingCommandService(new ProviderRegistry(List.of(provider)));

        var result = service.sendText(
                connection,
                new SendTextCommand(
                        connection.id(),
                        "conversation-fictional",
                        "participant-fictional",
                        "Fictional text",
                        "idempotency-17"));

        assertEquals(expectedDisposition, result.disposition());
        assertEquals(expectedMessageStatus, result.messageStatus());
        assertNotEquals(Message.Status.DELIVERED, result.messageStatus());
        assertEquals(1, provider.sendInvocations());
    }

    private static final class RecordingProvider implements MessagingProvider {
        private final String provider;
        private final MessagingChannel channel;
        private final SendOutcome outcome;
        private int sendInvocations;

        private RecordingProvider(
                String provider, MessagingChannel channel, SendOutcome outcome) {
            this.provider = provider;
            this.channel = channel;
            this.outcome = outcome;
        }

        @Override
        public String provider() {
            return provider;
        }

        @Override
        public MessagingChannel channel() {
            return channel;
        }

        @Override
        public SendOutcome sendText(SendTextCommand command) {
            sendInvocations++;
            return outcome;
        }

        private int sendInvocations() {
            return sendInvocations;
        }
    }
}
