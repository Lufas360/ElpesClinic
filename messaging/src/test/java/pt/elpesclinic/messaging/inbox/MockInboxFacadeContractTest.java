package pt.elpesclinic.messaging.inbox;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.api.ApiError;
import pt.elpesclinic.messaging.api.ApiRequest;
import pt.elpesclinic.messaging.api.InboxReadApi;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.ChannelIdentity;
import pt.elpesclinic.messaging.domain.LinkState;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.mock.MockInboundEvent;
import pt.elpesclinic.messaging.mock.MockMessagingProvider;

final class MockInboxFacadeContractTest {
    private static final Instant FROZEN_NOW = Instant.parse("2026-09-24T10:15:30Z");
    private static final Clock FROZEN_CLOCK = Clock.fixed(FROZEN_NOW, ZoneOffset.UTC);
    private static final String CLINIC_ID = "clinic-fictional";
    private static final String STAFF_ID = "staff-fictional";
    private static final String CONNECTION_ID = "connection-fictional";
    private static final InboxAccessScope SCOPE = new InboxAccessScope(CLINIC_ID, STAFF_ID);
    private static final ProviderNamespace NAMESPACE =
            new ProviderNamespace("mock", MessagingChannel.WHATSAPP, CONNECTION_ID);

    @Test
    void case15InboundForANewParticipantAppearsAsOneUnlinkedConversationAndHistoryItem() {
        var fixture = fixtureWithTextCapability();
        var inbound = inboundText(
                "event-inbound-15",
                "provider-message-inbound-15",
                "participant-inbound-15",
                "conversation-inbound-15",
                "Mensagem fictícia recebida.",
                Instant.parse("2026-09-24T10:14:00Z"));

        var received = fixture.facade().receive(inbound);

        var conversations = fixture.facade().listConversations(conversationQuery());
        assertEquals(1, conversations.items().size());
        var conversation = conversations.items().getFirst();
        assertEquals(inbound.conversationId(), conversation.id());
        assertEquals(LinkState.UNLINKED, conversation.participant().linkState());
        assertEquals("Contacto por associar", conversation.participant().displayName());
        assertEquals(Optional.empty(), conversation.participant().contact());
        assertEquals(1, conversation.unreadCount());
        assertTrue(conversation.pendingReply());
        assertEquals(inbound.content(), conversation.preview().orElseThrow());

        var history = fixture.facade().listMessages(historyQuery(inbound.conversationId()));
        assertEquals(1, history.items().size());
        assertEquals(received, history.items().getFirst());
        assertEquals(Message.Direction.INBOUND, history.items().getFirst().direction());
        assertEquals(Message.Status.RECEIVED, history.items().getFirst().status());
    }

    @Test
    void case16RepeatedOutboundCommandReusesOneResultAndOneVisibleMessage() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "16");
        fixture.provider().enqueueSendOutcome(
                SendOutcome.accepted("provider-message-outbound-16"));

        var first = fixture.facade().sendText(
                SCOPE, conversationId, "Resposta fictícia.", "idempotency-16");
        var repeated = fixture.facade().sendText(
                SCOPE, conversationId, "Resposta fictícia.", "idempotency-16");

        assertEquals(first, repeated, "the facade must reuse the recorded normalized result");
        assertEquals(SendOutcome.Disposition.ACCEPTED, first.disposition());
        assertEquals(1, fixture.provider().providerSendAttempts());

        var outbound = outboundMessages(fixture.facade(), conversationId);
        assertEquals(1, outbound.size());
        assertEquals("Resposta fictícia.", outbound.getFirst().content());
        assertEquals(Message.Status.ACCEPTED, outbound.getFirst().status());
        assertEquals(
                outbound.getFirst().id(),
                fixture.facade()
                        .findConversation(SCOPE, conversationId)
                        .orElseThrow()
                        .lastMessage()
                        .orElseThrow()
                        .messageId());
        assertEquals(
                "Resposta fictícia.",
                fixture.facade()
                        .findConversation(SCOPE, conversationId)
                        .orElseThrow()
                        .preview()
                        .orElseThrow());
    }

    @Test
    void case17IdempotencyKeyConflictsAcrossContentAndConversationWithoutAnotherAttempt() {
        var fixture = fixtureWithTextCapability();
        var firstConversation = seedConversation(fixture, "17-a");
        var secondConversation = seedConversation(fixture, "17-b");
        fixture.provider().enqueueSendOutcome(
                SendOutcome.accepted("provider-message-outbound-17"));

        var accepted = fixture.facade().sendText(
                SCOPE, firstConversation, "Primeira resposta fictícia.", "shared-key-17");
        var differentContent = fixture.facade().sendText(
                SCOPE, firstConversation, "Conteúdo fictício diferente.", "shared-key-17");
        var differentConversation = fixture.facade().sendText(
                SCOPE, secondConversation, "Primeira resposta fictícia.", "shared-key-17");
        var missingConversation = fixture.facade().sendText(
                SCOPE, "conversation-missing-17", "Primeira resposta fictícia.", "shared-key-17");

        assertEquals(SendOutcome.Disposition.ACCEPTED, accepted.disposition());
        assertEquals("IDEMPOTENCY_CONFLICT", differentContent.code());
        assertEquals("IDEMPOTENCY_CONFLICT", differentConversation.code());
        assertEquals("IDEMPOTENCY_CONFLICT", missingConversation.code());
        assertEquals(1, fixture.provider().providerSendAttempts());
        assertEquals(1, outboundMessages(fixture.facade(), firstConversation).size());
        assertTrue(outboundMessages(fixture.facade(), secondConversation).isEmpty());
    }

    @Test
    void case18RejectionDisconnectionAndTimeoutStayActionableWithoutFalseSuccessOrBlindRetry() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "18");
        fixture.provider().enqueueSendOutcome(SendOutcome.rejected("MOCK_PROVIDER_REJECTED"));
        fixture.provider().enqueueSendOutcome(SendOutcome.unknown("MOCK_PROVIDER_TIMEOUT"));

        var rejected = fixture.facade().sendText(
                SCOPE, conversationId, "Resposta rejeitada fictícia.", "rejected-18");
        var timedOut = fixture.facade().sendText(
                SCOPE, conversationId, "Resposta ambígua fictícia.", "timeout-18");
        var repeatedTimeout = fixture.facade().sendText(
                SCOPE, conversationId, "Resposta ambígua fictícia.", "timeout-18");
        fixture.facade().setConnected(false);
        var disconnected = fixture.facade().sendText(
                SCOPE, conversationId, "Resposta desligada fictícia.", "disconnected-18");

        assertEquals(SendOutcome.Disposition.REJECTED, rejected.disposition());
        assertEquals(Message.Status.FAILED, rejected.messageStatus());
        assertEquals(SendOutcome.Disposition.UNKNOWN, timedOut.disposition());
        assertEquals(Message.Status.UNKNOWN, timedOut.messageStatus());
        assertEquals(timedOut, repeatedTimeout, "an ambiguous send must not be retried blindly");
        assertEquals(SendOutcome.Disposition.REJECTED, disconnected.disposition());
        assertEquals("PROVIDER_DISCONNECTED", disconnected.code());
        assertEquals(Message.Status.FAILED, disconnected.messageStatus());
        assertEquals(2, fixture.provider().providerSendAttempts());

        var outbound = outboundMessages(fixture.facade(), conversationId);
        assertEquals(3, outbound.size(), "the repeated timeout must reuse its visible message");
        assertEquals(
                Map.of(
                        "Resposta rejeitada fictícia.", Message.Status.FAILED,
                        "Resposta ambígua fictícia.", Message.Status.UNKNOWN,
                        "Resposta desligada fictícia.", Message.Status.FAILED),
                outbound.stream().collect(java.util.stream.Collectors.toMap(
                        Message::content, Message::status)));
        assertTrue(
                fixture.facade()
                        .findConversation(SCOPE, conversationId)
                        .orElseThrow()
                        .pendingReply(),
                "failed and ambiguous attempts must not masquerade as a confirmed reply");
    }

    @Test
    void case19StatusEventsAndSelfEchoAdvanceOneMessageWithoutDuplicationOrRegression() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "19");
        var providerMessageId = "provider-message-outbound-19";
        fixture.provider().enqueueSendOutcome(SendOutcome.accepted(providerMessageId));
        fixture.facade().sendText(
                SCOPE, conversationId, "Resposta entregue fictícia.", "idempotency-19");
        var original = outboundMessages(fixture.facade(), conversationId).getFirst();

        assertTrue(fixture.facade().reconcileStatus(
                providerMessageId,
                Message.Status.DELIVERED,
                Instant.parse("2026-09-24T10:17:00Z")));
        assertFalse(fixture.facade().reconcileStatus(
                providerMessageId,
                Message.Status.SENT,
                Instant.parse("2026-09-24T10:18:00Z")));
        assertFalse(fixture.facade().reconcileStatus(
                providerMessageId,
                Message.Status.DELIVERED,
                Instant.parse("2026-09-24T10:19:00Z")));
        assertTrue(fixture.facade().reconcileStatus(
                providerMessageId,
                Message.Status.READ,
                Instant.parse("2026-09-24T10:20:00Z")));

        var echo = MockInboundEvent.selfEchoText(
                "event-self-echo-19",
                providerMessageId,
                "participant-19",
                conversationId,
                original.content(),
                Instant.parse("2026-09-24T10:16:00Z"));
        fixture.facade().receive(echo);

        var outbound = outboundMessages(fixture.facade(), conversationId);
        assertEquals(1, outbound.size());
        assertEquals(original.id(), outbound.getFirst().id());
        assertEquals(Message.Status.READ, outbound.getFirst().status());
        assertEquals(
                1,
                allMessages(fixture.facade(), conversationId).stream()
                        .filter(message -> message.providerMessageReference() != null)
                        .filter(message -> providerMessageId.equals(
                                message.providerMessageReference().externalId()))
                        .count());
    }

    @Test
    void case20LinkRefreshChangesOnlyTheApprovedContactProjection() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "20");
        var beforeConversation = fixture.facade().findConversation(SCOPE, conversationId).orElseThrow();
        var beforeMessageIds = messageIds(fixture.facade(), conversationId);
        var participant = beforeConversation.participant();
        var linkedIdentity = new ChannelIdentity(
                participant.identityId(),
                participant.namespace().provider(),
                participant.namespace().channel().name().toLowerCase(),
                participant.namespace().connectionId(),
                "participant-20",
                "Provider name must not replace approved contact",
                null,
                "contact-approved-20",
                LinkState.LINKED,
                FROZEN_NOW.minusSeconds(60),
                FROZEN_NOW,
                1);
        var approvedContact = new ContactSummary("contact-approved-20", "Contacto Fictício Aprovado");

        fixture.facade().refreshIdentity(linkedIdentity, Optional.of(approvedContact));

        var afterConversation = fixture.facade().findConversation(SCOPE, conversationId).orElseThrow();
        assertEquals(beforeConversation.id(), afterConversation.id());
        assertEquals(beforeMessageIds, messageIds(fixture.facade(), conversationId));
        assertEquals(LinkState.LINKED, afterConversation.participant().linkState());
        assertEquals(Optional.of(approvedContact), afterConversation.participant().contact());
        assertEquals(approvedContact.displayName(), afterConversation.participant().displayName());
        assertNotEquals(beforeConversation.participant(), afterConversation.participant());
    }

    @Test
    void case21ReadContractKeepsInjectionTextInertAndReplacesUnsupportedRawContent() {
        var fixture = fixtureWithTextCapability();
        var conversationId = "conversation-21";
        var injection = "<img src=x onerror=alert('fictional')>; DROP TABLE messages; ${7 * 7}";
        var rawUnsupported = "raw-binary-metadata-fictional-21";
        fixture.facade().receive(inboundText(
                "event-text-21",
                "provider-message-text-21",
                "participant-21",
                conversationId,
                injection,
                Instant.parse("2026-09-24T10:13:00Z")));
        fixture.facade().receive(MockInboundEvent.unsupported(
                "event-unsupported-21",
                "provider-message-unsupported-21",
                "participant-21",
                conversationId,
                rawUnsupported,
                Instant.parse("2026-09-24T10:14:00Z")));

        var messages = allMessages(fixture.facade(), conversationId);
        assertEquals(2, messages.size());
        assertEquals(Message.Type.TEXT, messages.get(0).type());
        assertEquals(injection, messages.get(0).content());
        assertEquals(Message.Type.UNSUPPORTED, messages.get(1).type());
        assertEquals("Conteúdo não suportado.", messages.get(1).content());
        assertFalse(messages.get(1).content().contains(rawUnsupported));
        assertEquals(
                "Conteúdo não suportado.",
                fixture.facade()
                        .findConversation(SCOPE, conversationId)
                        .orElseThrow()
                        .preview()
                        .orElseThrow());
    }

    @Test
    void case22ReadsSurviveDisconnectionAndUnsupportedSendsNeverInvokeTheProvider() {
        var disconnectedFixture = fixtureWithTextCapability();
        var conversationId = seedConversation(disconnectedFixture, "22-disconnected");
        var before = allMessages(disconnectedFixture.facade(), conversationId);
        disconnectedFixture.facade().setConnected(false);

        assertEquals(
                conversationId,
                disconnectedFixture
                        .facade()
                        .findConversation(SCOPE, conversationId)
                        .orElseThrow()
                        .id());
        assertEquals(before, allMessages(disconnectedFixture.facade(), conversationId));
        var disconnected = disconnectedFixture.facade().sendText(
                SCOPE, conversationId, "Resposta indisponível fictícia.", "disconnected-22");
        assertEquals("PROVIDER_DISCONNECTED", disconnected.code());
        assertEquals(0, disconnectedFixture.provider().providerSendAttempts());

        var unsupportedFixture = fixture(Set.of());
        var unsupportedConversation = seedConversation(unsupportedFixture, "22-unsupported");
        var unsupported = unsupportedFixture.facade().sendText(
                SCOPE,
                unsupportedConversation,
                "Resposta não suportada fictícia.",
                "unsupported-22");

        assertEquals("UNSUPPORTED_CAPABILITY", unsupported.code());
        assertEquals(0, unsupportedFixture.provider().providerSendAttempts());
    }

    @Test
    void case23EligibleInboundPermitsFreeTextAndExposesItThroughTheExistingHistoryContract() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "23-eligible");
        fixture.provider().enqueueSendOutcome(
                SendOutcome.accepted("provider-message-outbound-23-eligible"));

        var outcome = fixture.facade().sendText(
                SCOPE,
                conversationId,
                "Resposta livre fictícia dentro da janela.",
                "idempotency-23-eligible");

        assertEquals(SendOutcome.Disposition.ACCEPTED, outcome.disposition());
        assertEquals(1, fixture.provider().providerSendAttempts());
        assertEquals(
                List.of(
                        "Mensagem inicial fictícia 23-eligible.",
                        "Resposta livre fictícia dentro da janela."),
                allMessages(fixture.facade(), conversationId).stream().map(Message::content).toList());
    }

    @Test
    void case24OptedOutRecipientsRejectFreeTextAndTemplatesBeforeAnyProviderAttempt() {
        var fixture = fixture(Set.of(MessagingCapability.TEXT, MessagingCapability.TEMPLATES));
        var conversationId = seedConversation(fixture, "24-opted-out");
        fixture.facade().setRecipientOptedOut(conversationId, true);

        var freeText = fixture.facade().sendText(
                SCOPE,
                conversationId,
                "Resposta livre fictícia bloqueada.",
                "idempotency-24-free-text");
        var template = fixture.facade().sendApprovedTemplate(
                SCOPE,
                conversationId,
                "Modelo aprovado fictício bloqueado.",
                "idempotency-24-template");

        assertEquals(SendOutcome.Disposition.REJECTED, freeText.disposition());
        assertEquals("OPTED_OUT", freeText.code());
        assertEquals(SendOutcome.Disposition.REJECTED, template.disposition());
        assertEquals("OPTED_OUT", template.code());
        assertEquals(0, fixture.provider().providerSendAttempts());
        assertEquals(
                List.of(Message.Status.FAILED, Message.Status.FAILED),
                outboundMessages(fixture.facade(), conversationId).stream()
                        .map(Message::status)
                        .toList());
    }

    @Test
    void case25FreeTextOutsideTheWindowRequiresATemplateButAnApprovedTemplateIsSent() {
        var fixture = fixture(Set.of(MessagingCapability.TEXT, MessagingCapability.TEMPLATES));
        var conversationId = "conversation-25-template-required";
        fixture.facade().receive(inboundText(
                "event-25-expired",
                "provider-message-inbound-25-expired",
                "participant-25-expired",
                conversationId,
                "Mensagem inicial fictícia antiga.",
                FROZEN_NOW.minus(Duration.ofHours(24)).minusSeconds(1)));

        var freeText = fixture.facade().sendText(
                SCOPE,
                conversationId,
                "Resposta livre fictícia fora da janela.",
                "idempotency-25-free-text");

        assertEquals(SendOutcome.Disposition.REJECTED, freeText.disposition());
        assertEquals("TEMPLATE_REQUIRED", freeText.code());
        assertEquals(0, fixture.provider().providerSendAttempts());

        fixture.provider().enqueueSendOutcome(
                SendOutcome.accepted("provider-message-outbound-25-template"));
        var template = fixture.facade().sendApprovedTemplate(
                SCOPE,
                conversationId,
                "Modelo aprovado fictício fora da janela.",
                "idempotency-25-template");

        assertEquals(SendOutcome.Disposition.ACCEPTED, template.disposition());
        assertEquals(1, fixture.provider().providerSendAttempts());
    }

    @Test
    void approvedTemplatesWithoutTheTemplatesCapabilityNeverReachTheProvider() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "template-capability");

        var outcome = fixture.facade().sendApprovedTemplate(
                SCOPE,
                conversationId,
                "Modelo aprovado fictício sem capacidade.",
                "idempotency-template-capability");

        assertEquals(SendOutcome.Disposition.UNSUPPORTED, outcome.disposition());
        assertEquals("UNSUPPORTED_CAPABILITY", outcome.code());
        assertEquals(0, fixture.provider().providerSendAttempts());
        assertTrue(outboundMessages(fixture.facade(), conversationId).isEmpty());
    }

    @Test
    void rejectsAProviderFromAnotherConnectionEvenWhenProviderAndChannelMatch() {
        var connection = new ChannelConnection(
                CONNECTION_ID,
                NAMESPACE.provider(),
                NAMESPACE.channel(),
                Set.of(MessagingCapability.TEXT));
        var otherNamespace = new ProviderNamespace(
                NAMESPACE.provider(), NAMESPACE.channel(), "connection-fictional-other");
        var provider = new MockMessagingProvider(otherNamespace, FROZEN_CLOCK);

        assertThrows(
                IllegalArgumentException.class,
                () -> new MockInboxFacade(CLINIC_ID, connection, provider, FROZEN_CLOCK));
    }

    @Test
    void rejectsConversationAndHistoryCursorsReplayedAcrossClinicScopes() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "cursor-a");
        seedConversation(fixture, "cursor-b");
        fixture.facade().receive(inboundText(
                "event-cursor-second",
                "provider-message-cursor-second",
                "participant-cursor-a",
                conversationId,
                "Segunda mensagem fictícia.",
                Instant.parse("2026-09-24T10:14:30Z")));
        var oneConversation = new ConversationQuery(
                SCOPE, 1, Optional.empty(), Optional.empty(), false, false, Optional.empty());
        var oneMessage = new HistoryQuery(SCOPE, conversationId, 1, Optional.empty());
        var conversationCursor = fixture.facade()
                .listConversations(oneConversation)
                .nextCursor()
                .orElseThrow();
        var historyCursor = fixture.facade()
                .listMessages(oneMessage)
                .nextCursor()
                .orElseThrow();
        var otherScope = new InboxAccessScope("clinic-fictional-other", "staff-fictional");

        assertThrows(
                InvalidCursorException.class,
                () -> fixture.facade().listConversations(new ConversationQuery(
                        otherScope,
                        1,
                        Optional.of(conversationCursor),
                        Optional.empty(),
                        false,
                        false,
                        Optional.empty())));
        assertThrows(
                InvalidCursorException.class,
                () -> fixture.facade().validateCursor(new HistoryQuery(
                        otherScope, conversationId, 1, Optional.of(historyCursor))));
    }

    @Test
    void lateFailureRestoresPendingReplyWithoutOverridingNewerRepliesOrInboundMessages() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "late-failure");
        var firstProviderMessageId = "provider-message-late-failure-first";
        fixture.provider().enqueueSendOutcome(SendOutcome.accepted(firstProviderMessageId));

        fixture.facade().sendText(
                SCOPE, conversationId, "Primeira resposta fictícia.", "late-failure-first");
        assertFalse(fixture.facade()
                .findConversation(SCOPE, conversationId)
                .orElseThrow()
                .pendingReply());

        assertTrue(fixture.facade().reconcileStatus(
                firstProviderMessageId,
                Message.Status.FAILED,
                Instant.parse("2026-09-24T10:16:00Z")));
        assertTrue(fixture.facade()
                .findConversation(SCOPE, conversationId)
                .orElseThrow()
                .pendingReply());

        fixture.provider().enqueueSendOutcome(
                SendOutcome.accepted("provider-message-late-failure-second"));
        fixture.facade().sendText(
                SCOPE, conversationId, "Segunda resposta fictícia.", "late-failure-second");
        assertFalse(fixture.facade()
                .findConversation(SCOPE, conversationId)
                .orElseThrow()
                .pendingReply());

        fixture.facade().receive(inboundText(
                "event-late-failure-new-inbound",
                "provider-message-late-failure-new-inbound",
                "participant-late-failure",
                conversationId,
                "Nova pergunta fictícia.",
                FROZEN_NOW));
        assertTrue(fixture.facade()
                .findConversation(SCOPE, conversationId)
                .orElseThrow()
                .pendingReply());

        var recoveredProviderMessageId = "provider-message-late-failure-recovered";
        fixture.provider().enqueueSendOutcome(new SendOutcome(
                SendOutcome.Disposition.UNKNOWN,
                "MOCK_PROVIDER_TIMEOUT",
                recoveredProviderMessageId,
                Message.Status.UNKNOWN));
        fixture.facade().sendText(
                SCOPE, conversationId, "Resposta reconciliada fictícia.", "late-failure-recovered");
        assertTrue(fixture.facade()
                .findConversation(SCOPE, conversationId)
                .orElseThrow()
                .pendingReply());

        assertTrue(fixture.facade().reconcileStatus(
                recoveredProviderMessageId,
                Message.Status.DELIVERED,
                Instant.parse("2026-09-24T10:18:00Z")));
        assertFalse(fixture.facade()
                .findConversation(SCOPE, conversationId)
                .orElseThrow()
                .pendingReply());
    }

    @Test
    void inaccessibleHistoryUsesSafeNotFoundWhileDirectPortReadsRemainGuarded() {
        var fixture = fixtureWithTextCapability();
        var conversationId = seedConversation(fixture, "inaccessible-history");
        var otherScope = new InboxAccessScope("clinic-fictional-other", STAFF_ID);
        var authorizedApi = new InboxReadApi(() -> SCOPE, fixture.facade());
        var unauthorizedApi = new InboxReadApi(() -> otherScope, fixture.facade());

        var missing = authorizedApi.handle(ApiRequest.get(
                "/api/v1/conversations/conversation-missing/messages"));
        var inaccessible = unauthorizedApi.handle(ApiRequest.get(
                "/api/v1/conversations/" + conversationId + "/messages"));

        assertEquals(missing, inaccessible);
        assertEquals(404, inaccessible.statusCode());
        assertEquals(new ApiError("CONVERSATION_NOT_FOUND"), inaccessible.body());
        assertThrows(
                SecurityException.class,
                () -> fixture.facade().listMessages(new HistoryQuery(
                        otherScope, conversationId, CursorPage.MAX_LIMIT, Optional.empty())));
    }

    private static Fixture fixtureWithTextCapability() {
        return fixture(Set.of(MessagingCapability.TEXT));
    }

    private static Fixture fixture(Set<MessagingCapability> capabilities) {
        var connection = new ChannelConnection(
                CONNECTION_ID, NAMESPACE.provider(), NAMESPACE.channel(), capabilities);
        var provider = new MockMessagingProvider(NAMESPACE, FROZEN_CLOCK);
        return new Fixture(
                new MockInboxFacade(CLINIC_ID, connection, provider, FROZEN_CLOCK), provider);
    }

    private static String seedConversation(Fixture fixture, String suffix) {
        var conversationId = "conversation-" + suffix;
        fixture.facade().receive(inboundText(
                "event-" + suffix,
                "provider-message-inbound-" + suffix,
                "participant-" + suffix,
                conversationId,
                "Mensagem inicial fictícia " + suffix + ".",
                Instant.parse("2026-09-24T10:14:00Z")));
        return conversationId;
    }

    private static MockInboundEvent inboundText(
            String eventId,
            String providerMessageId,
            String participantId,
            String conversationId,
            String content,
            Instant occurredAt) {
        return MockInboundEvent.text(
                eventId,
                providerMessageId,
                participantId,
                conversationId,
                content,
                occurredAt);
    }

    private static ConversationQuery conversationQuery() {
        return new ConversationQuery(
                SCOPE,
                CursorPage.MAX_LIMIT,
                Optional.empty(),
                Optional.empty(),
                false,
                false,
                Optional.empty());
    }

    private static HistoryQuery historyQuery(String conversationId) {
        return new HistoryQuery(
                SCOPE, conversationId, CursorPage.MAX_LIMIT, Optional.empty());
    }

    private static List<Message> allMessages(MockInboxFacade facade, String conversationId) {
        return facade.listMessages(historyQuery(conversationId)).items();
    }

    private static List<Message> outboundMessages(MockInboxFacade facade, String conversationId) {
        return allMessages(facade, conversationId).stream()
                .filter(message -> message.direction() == Message.Direction.OUTBOUND)
                .toList();
    }

    private static List<String> messageIds(MockInboxFacade facade, String conversationId) {
        return allMessages(facade, conversationId).stream().map(Message::id).toList();
    }

    private record Fixture(MockInboxFacade facade, MockMessagingProvider provider) {}
}
