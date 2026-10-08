package pt.elpesclinic.messaging.api;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.LinkState;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;
import pt.elpesclinic.messaging.inbox.ContactSummary;
import pt.elpesclinic.messaging.inbox.ConversationParticipant;
import pt.elpesclinic.messaging.inbox.ConversationQuery;
import pt.elpesclinic.messaging.inbox.ConversationSummary;
import pt.elpesclinic.messaging.inbox.CursorPage;
import pt.elpesclinic.messaging.inbox.HistoryQuery;
import pt.elpesclinic.messaging.inbox.InboxAccessScope;
import pt.elpesclinic.messaging.inbox.InboxQueryPort;
import pt.elpesclinic.messaging.inbox.InvalidCursorException;
import pt.elpesclinic.messaging.inbox.LastMessageSummary;
import pt.elpesclinic.messaging.inbox.OpaqueCursor;

class InboxReadApiTest {
    private static final InboxAccessScope SCOPE = new InboxAccessScope("clinic-fictional", "staff-fictional");
    private static final ProviderNamespace NAMESPACE = new ProviderNamespace(
            "meta", MessagingChannel.WHATSAPP, "connection-private");

    @Test
    void listsConversationsWithServerScopeCombinedFiltersAndSafeProjection() {
        var port = new RecordingPort();
        port.conversations = new CursorPage<>(
                List.of(linkedConversation()), 25, Optional.of(new OpaqueCursor("cursor-private")));
        var api = api(port);

        var response = api.handle(ApiRequest.get(
                "/api/v1/conversations?limit=25&after=opaque-client&channel=WHATSAPP"
                        + "&unread=true&pending=true&assignedTo=staff-fictional"));

        assertEquals(200, response.statusCode());
        var body = assertInstanceOf(InboxReadApi.ConversationListResponse.class, response.body());
        assertEquals(1, body.conversations().size());
        var conversation = body.conversations().get(0);
        assertEquals("conversation-fictional", conversation.id());
        assertEquals("Pessoa Fictícia", conversation.displayName());
        assertEquals(MessagingChannel.WHATSAPP, conversation.channel());
        assertEquals(LinkState.LINKED, conversation.linkState());
        assertEquals("contact-fictional", conversation.contact().id());
        assertEquals(25, body.page().limit());
        assertTrue(body.page().hasMore());
        assertEquals("cursor-private", body.page().nextCursor());

        var query = port.conversationQueries.get(0);
        assertEquals(SCOPE, query.scope());
        assertEquals(25, query.limit());
        assertEquals("opaque-client", query.after().orElseThrow().value());
        assertEquals(MessagingChannel.WHATSAPP, query.channel().orElseThrow());
        assertTrue(query.unreadOnly());
        assertTrue(query.pendingOnly());
        assertEquals("staff-fictional", query.assignedStaffId().orElseThrow());
        assertFalse(conversation.toString().contains("connection-private"));
        assertFalse(conversation.toString().contains("identity-private"));
    }

    @Test
    void returnsAnEmptySuccessfulPage() {
        var port = new RecordingPort();
        var response = api(port).handle(ApiRequest.get("/api/v1/conversations"));

        assertEquals(200, response.statusCode());
        var body = assertInstanceOf(InboxReadApi.ConversationListResponse.class, response.body());
        assertTrue(body.conversations().isEmpty());
        assertEquals(20, body.page().limit());
        assertFalse(body.page().hasMore());
    }

    @Test
    void historyIncludesAnAuthorizedHeaderAndChronologicalSafeMessages() {
        var port = new RecordingPort();
        port.conversation = Optional.of(linkedConversation());
        port.messages = new CursorPage<>(List.of(
                message("message-later", Instant.parse("2026-01-02T10:00:00Z")),
                message("message-b", Instant.parse("2026-01-01T10:00:00Z")),
                message("message-a", Instant.parse("2026-01-01T10:00:00Z"))), 10, Optional.empty());

        var response = api(port).handle(ApiRequest.get(
                "/api/v1/conversations/conversation-fictional/messages?limit=10"));

        assertEquals(200, response.statusCode());
        var body = assertInstanceOf(InboxReadApi.ConversationHistoryResponse.class, response.body());
        assertEquals("conversation-fictional", body.conversation().id());
        assertEquals(List.of("message-a", "message-b", "message-later"),
                body.messages().stream().map(InboxReadApi.MessageResponse::id).toList());
        assertEquals("Mensagem fictícia", body.messages().get(0).content());
        assertFalse(body.toString().contains("provider-event-private"));
        assertFalse(body.toString().contains("provider-message-private"));
        assertFalse(body.toString().contains("participant-private"));
        assertEquals(SCOPE, port.historyQueries.get(0).scope());
        assertEquals("conversation-fictional", port.historyQueries.get(0).conversationId());
    }

    @Test
    void rejectsMalformedQueriesBeforeResolvingScopeOrCallingThePort() {
        var port = new RecordingPort();
        var scopeCalls = new AtomicInteger();
        var api = new InboxReadApi(() -> {
            scopeCalls.incrementAndGet();
            return SCOPE;
        }, port);
        var invalidPaths = List.of(
                "/api/v1/conversations?limit=0",
                "/api/v1/conversations?limit=101",
                "/api/v1/conversations?limit=abc",
                "/api/v1/conversations?unread=yes",
                "/api/v1/conversations?channel=EMAIL",
                "/api/v1/conversations?unknown=value",
                "/api/v1/conversations?limit=10&limit=20",
                "/api/v1/conversations?after=%ZZ",
                "/api/v1/conversations/bad%2Fid/messages",
                "/api/v1/conversations/conversation-fictional/messages?pending=true");

        for (var path : invalidPaths) {
            var response = api.handle(ApiRequest.get(path));
            assertEquals(400, response.statusCode(), path);
            assertInstanceOf(ApiError.class, response.body());
        }
        assertEquals(0, scopeCalls.get());
        assertTrue(port.conversationQueries.isEmpty());
        assertTrue(port.historyQueries.isEmpty());
        assertEquals(0, port.findCalls);
    }

    @Test
    void missingAndInaccessibleConversationsUseTheSameSafeNotFoundResponse() {
        var port = new RecordingPort();
        var api = api(port);

        var missing = api.handle(ApiRequest.get(
                "/api/v1/conversations/conversation-missing/messages"));
        var inaccessible = api.handle(ApiRequest.get(
                "/api/v1/conversations/conversation-inaccessible/messages"));

        assertEquals(missing, inaccessible);
        assertEquals(404, missing.statusCode());
        assertEquals("CONVERSATION_NOT_FOUND", ((ApiError) missing.body()).code());
        assertEquals(0, port.historyQueries.size());
    }

    @Test
    void translatesInvalidCursorWithoutEchoingIt() {
        var port = new RecordingPort();
        port.cursorFailure = true;
        var response = api(port).handle(ApiRequest.get(
                "/api/v1/conversations?after=secret-cursor-value"));

        assertEquals(400, response.statusCode());
        var error = assertInstanceOf(ApiError.class, response.body());
        assertEquals("INVALID_CURSOR", error.code());
        assertFalse(error.toString().contains("secret-cursor-value"));
    }

    @Test
    void rejectsAnInvalidHistoryCursorBeforeConversationLookupWithoutEchoingIt() {
        var port = new RecordingPort();
        port.historyCursorFailure = true;

        var response = api(port).handle(ApiRequest.get(
                "/api/v1/conversations/conversation-missing/messages?after=secret-history-cursor"));

        assertEquals(400, response.statusCode());
        var error = assertInstanceOf(ApiError.class, response.body());
        assertEquals("INVALID_CURSOR", error.code());
        assertFalse(error.toString().contains("secret-history-cursor"));
        assertEquals(0, port.findCalls);
        assertTrue(port.historyQueries.isEmpty());
    }

    private static InboxReadApi api(RecordingPort port) {
        return new InboxReadApi(() -> SCOPE, port);
    }

    private static ConversationSummary linkedConversation() {
        var participant = new ConversationParticipant(
                "identity-private",
                NAMESPACE,
                "Pessoa Fictícia",
                LinkState.LINKED,
                Optional.of(new ContactSummary("contact-fictional", "Pessoa Fictícia")));
        return new ConversationSummary(
                "conversation-fictional",
                participant,
                2,
                true,
                Optional.of("staff-fictional"),
                Optional.of(new LastMessageSummary(
                        "last-message-fictional",
                        Message.Direction.INBOUND,
                        "Pré-visualização fictícia",
                        Message.Status.RECEIVED,
                        Instant.parse("2026-01-02T10:00:00Z"))));
    }

    private static Message message(String id, Instant occurredAt) {
        return new Message(
                id,
                "conversation-fictional",
                NAMESPACE,
                ProviderReference.event(NAMESPACE, "provider-event-private"),
                ProviderReference.message(NAMESPACE, "provider-message-private"),
                ProviderReference.participant(NAMESPACE, "participant-private"),
                Message.Direction.INBOUND,
                Message.Type.TEXT,
                "Mensagem fictícia",
                Message.Status.RECEIVED,
                occurredAt,
                occurredAt.plusSeconds(1));
    }

    private static final class RecordingPort implements InboxQueryPort {
        private final List<ConversationQuery> conversationQueries = new ArrayList<>();
        private final List<HistoryQuery> historyQueries = new ArrayList<>();
        private CursorPage<ConversationSummary> conversations =
                new CursorPage<>(List.of(), 20, Optional.empty());
        private CursorPage<Message> messages =
                new CursorPage<>(List.of(), 20, Optional.empty());
        private Optional<ConversationSummary> conversation = Optional.empty();
        private int findCalls;
        private boolean cursorFailure;
        private boolean historyCursorFailure;

        @Override
        public CursorPage<ConversationSummary> listConversations(ConversationQuery query) {
            conversationQueries.add(query);
            if (cursorFailure) {
                throw new InvalidCursorException();
            }
            return conversations;
        }

        @Override
        public Optional<ConversationSummary> findConversation(
                InboxAccessScope scope, String conversationId) {
            findCalls++;
            return conversation;
        }

        @Override
        public void validateCursor(HistoryQuery query) {
            if (historyCursorFailure) {
                throw new InvalidCursorException();
            }
        }

        @Override
        public CursorPage<Message> listMessages(HistoryQuery query) {
            historyQueries.add(query);
            return messages;
        }
    }
}
