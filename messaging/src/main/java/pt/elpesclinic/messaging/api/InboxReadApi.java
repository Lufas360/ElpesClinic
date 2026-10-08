package pt.elpesclinic.messaging.api;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.function.Supplier;
import java.util.regex.Pattern;
import pt.elpesclinic.messaging.domain.LinkState;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.inbox.ContactSummary;
import pt.elpesclinic.messaging.inbox.ConversationQuery;
import pt.elpesclinic.messaging.inbox.ConversationSummary;
import pt.elpesclinic.messaging.inbox.CursorPage;
import pt.elpesclinic.messaging.inbox.HistoryQuery;
import pt.elpesclinic.messaging.inbox.InboxAccessScope;
import pt.elpesclinic.messaging.inbox.InboxQueryPort;
import pt.elpesclinic.messaging.inbox.InvalidCursorException;
import pt.elpesclinic.messaging.inbox.LastMessageSummary;
import pt.elpesclinic.messaging.inbox.OpaqueCursor;

/** Framework-neutral read boundary for the shared inbox. */
public final class InboxReadApi {
    private static final String LIST_PATH = "/api/v1/conversations";
    private static final Pattern HISTORY_PATH =
            Pattern.compile("^/api/v1/conversations/([A-Za-z0-9_-]+)/messages$");
    private static final Pattern SAFE_ID = Pattern.compile("^[A-Za-z0-9_-]+$");
    private static final Set<String> LIST_PARAMETERS =
            Set.of("limit", "after", "channel", "unread", "pending", "assignedTo");
    private static final Set<String> HISTORY_PARAMETERS = Set.of("limit", "after");
    private static final int DEFAULT_LIMIT = 20;
    private static final int MAX_CURSOR_LENGTH = 2048;

    private final Supplier<InboxAccessScope> accessScope;
    private final InboxQueryPort queryPort;

    public InboxReadApi(Supplier<InboxAccessScope> accessScope, InboxQueryPort queryPort) {
        this.accessScope = Objects.requireNonNull(accessScope, "accessScope must not be null");
        this.queryPort = Objects.requireNonNull(queryPort, "queryPort must not be null");
    }

    public ApiResponse handle(ApiRequest request) {
        Objects.requireNonNull(request, "request must not be null");
        if (!request.method().equals("GET")) {
            return error(404, "NOT_FOUND");
        }

        var target = RequestTarget.parse(request.path());
        if (target.isEmpty()) {
            return error(400, "INVALID_QUERY");
        }
        var parsed = target.orElseThrow();
        if (parsed.path().equals(LIST_PATH)) {
            return listConversations(parsed.parameters());
        }
        var history = HISTORY_PATH.matcher(parsed.path());
        if (history.matches()) {
            return listMessages(history.group(1), parsed.parameters());
        }
        if (parsed.path().startsWith("/api/v1/conversations/")
                && parsed.path().endsWith("/messages")) {
            return error(400, "INVALID_ID");
        }
        return error(404, "NOT_FOUND");
    }

    private ApiResponse listConversations(Map<String, String> parameters) {
        if (!LIST_PARAMETERS.containsAll(parameters.keySet())) {
            return error(400, "INVALID_QUERY");
        }
        var parsed = CommonQuery.parse(parameters);
        if (parsed.isEmpty()) {
            return error(400, "INVALID_QUERY");
        }
        Optional<MessagingChannel> channel;
        try {
            channel = optional(parameters, "channel").map(MessagingChannel::valueOf);
        } catch (IllegalArgumentException error) {
            return error(400, "INVALID_QUERY");
        }
        var unread = strictBoolean(parameters, "unread");
        var pending = strictBoolean(parameters, "pending");
        var assignedTo = optionalSafeId(parameters, "assignedTo");
        if (unread.isEmpty() || pending.isEmpty() || assignedTo == null) {
            return error(400, "INVALID_QUERY");
        }

        var common = parsed.orElseThrow();
        var query = new ConversationQuery(
                requiredScope(),
                common.limit(),
                common.after(),
                channel,
                unread.orElseThrow(),
                pending.orElseThrow(),
                assignedTo);
        try {
            var page = Objects.requireNonNull(
                    queryPort.listConversations(query), "conversation page must not be null");
            return ApiResponse.json(200, ConversationListResponse.from(page));
        } catch (InvalidCursorException error) {
            return error(400, "INVALID_CURSOR");
        }
    }

    private ApiResponse listMessages(String conversationId, Map<String, String> parameters) {
        if (!SAFE_ID.matcher(conversationId).matches()) {
            return error(400, "INVALID_ID");
        }
        if (!HISTORY_PARAMETERS.containsAll(parameters.keySet())) {
            return error(400, "INVALID_QUERY");
        }
        var parsed = CommonQuery.parse(parameters);
        if (parsed.isEmpty()) {
            return error(400, "INVALID_QUERY");
        }

        var common = parsed.orElseThrow();
        var scope = requiredScope();
        var query = new HistoryQuery(scope, conversationId, common.limit(), common.after());
        try {
            queryPort.validateCursor(query);
            var conversation = Objects.requireNonNull(
                            queryPort.findConversation(scope, conversationId),
                            "conversation lookup must not be null")
                    .orElse(null);
            if (conversation == null) {
                return error(404, "CONVERSATION_NOT_FOUND");
            }
            var page = Objects.requireNonNull(
                    queryPort.listMessages(query),
                    "message page must not be null");
            if (page.items().stream()
                    .anyMatch(message -> !message.conversationId().equals(conversationId))) {
                throw new IllegalStateException("Message page crossed a conversation boundary");
            }
            return ApiResponse.json(200, ConversationHistoryResponse.from(conversation, page));
        } catch (InvalidCursorException error) {
            return error(400, "INVALID_CURSOR");
        }
    }

    private InboxAccessScope requiredScope() {
        return Objects.requireNonNull(accessScope.get(), "access scope must not be null");
    }

    private static Optional<Boolean> strictBoolean(Map<String, String> parameters, String name) {
        var value = parameters.get(name);
        if (value == null) {
            return Optional.of(false);
        }
        if (value.equals("true")) {
            return Optional.of(true);
        }
        if (value.equals("false")) {
            return Optional.of(false);
        }
        return Optional.empty();
    }

    private static Optional<String> optionalSafeId(Map<String, String> parameters, String name) {
        var value = parameters.get(name);
        if (value == null) {
            return Optional.empty();
        }
        return SAFE_ID.matcher(value).matches() ? Optional.of(value) : null;
    }

    private static Optional<String> optional(Map<String, String> parameters, String name) {
        return Optional.ofNullable(parameters.get(name));
    }

    private static ApiResponse error(int statusCode, String code) {
        return ApiResponse.json(statusCode, new ApiError(code));
    }

    private record CommonQuery(int limit, Optional<OpaqueCursor> after) {
        private static Optional<CommonQuery> parse(Map<String, String> parameters) {
            int limit = DEFAULT_LIMIT;
            var rawLimit = parameters.get("limit");
            if (rawLimit != null) {
                if (!rawLimit.matches("[0-9]{1,3}")) {
                    return Optional.empty();
                }
                limit = Integer.parseInt(rawLimit);
                if (limit < 1 || limit > CursorPage.MAX_LIMIT) {
                    return Optional.empty();
                }
            }
            var rawCursor = parameters.get("after");
            if (rawCursor != null && (rawCursor.isBlank()
                    || rawCursor.length() > MAX_CURSOR_LENGTH
                    || rawCursor.indexOf('\0') >= 0)) {
                return Optional.empty();
            }
            return Optional.of(new CommonQuery(
                    limit,
                    rawCursor == null
                            ? Optional.empty()
                            : Optional.of(new OpaqueCursor(rawCursor))));
        }
    }

    private record RequestTarget(String path, Map<String, String> parameters) {
        private RequestTarget {
            parameters = Map.copyOf(parameters);
        }

        private static Optional<RequestTarget> parse(String target) {
            var separator = target.indexOf('?');
            var path = separator < 0 ? target : target.substring(0, separator);
            var rawQuery = separator < 0 ? "" : target.substring(separator + 1);
            if (path.isBlank() || path.indexOf('\0') >= 0) {
                return Optional.empty();
            }
            var parameters = new LinkedHashMap<String, String>();
            if (!rawQuery.isEmpty()) {
                for (var pair : rawQuery.split("&", -1)) {
                    var parts = pair.split("=", 2);
                    if (parts.length != 2 || parts[0].isEmpty()) {
                        return Optional.empty();
                    }
                    try {
                        var name = URLDecoder.decode(parts[0], StandardCharsets.UTF_8);
                        var value = URLDecoder.decode(parts[1], StandardCharsets.UTF_8);
                        if (name.isBlank() || parameters.putIfAbsent(name, value) != null) {
                            return Optional.empty();
                        }
                    } catch (IllegalArgumentException error) {
                        return Optional.empty();
                    }
                }
            }
            return Optional.of(new RequestTarget(path, parameters));
        }
    }

    public record ConversationListResponse(
            List<ConversationResponse> conversations, PageResponse page) {
        public ConversationListResponse {
            conversations = List.copyOf(conversations);
            Objects.requireNonNull(page, "page must not be null");
        }

        private static ConversationListResponse from(CursorPage<ConversationSummary> page) {
            return new ConversationListResponse(
                    page.items().stream().map(ConversationResponse::from).toList(),
                    PageResponse.from(page));
        }
    }

    public record ConversationHistoryResponse(
            ConversationResponse conversation, List<MessageResponse> messages, PageResponse page) {
        public ConversationHistoryResponse {
            Objects.requireNonNull(conversation, "conversation must not be null");
            messages = List.copyOf(messages);
            Objects.requireNonNull(page, "page must not be null");
        }

        private static ConversationHistoryResponse from(
                ConversationSummary conversation, CursorPage<Message> page) {
            var messages = new ArrayList<>(page.items());
            messages.sort(MessageResponse.ORDERING);
            return new ConversationHistoryResponse(
                    ConversationResponse.from(conversation),
                    messages.stream().map(MessageResponse::from).toList(),
                    PageResponse.from(page));
        }
    }

    public record ConversationResponse(
            String id,
            String displayName,
            MessagingChannel channel,
            LinkState linkState,
            ContactResponse contact,
            int unreadCount,
            boolean pendingReply,
            String assignedStaffId,
            LastMessageResponse lastMessage) {
        private static ConversationResponse from(ConversationSummary source) {
            return new ConversationResponse(
                    source.id(),
                    source.participant().displayName(),
                    source.participant().channel(),
                    source.participant().linkState(),
                    source.participant().contact().map(ContactResponse::from).orElse(null),
                    source.unreadCount(),
                    source.pendingReply(),
                    source.assignedStaffId().orElse(null),
                    source.lastMessage().map(LastMessageResponse::from).orElse(null));
        }
    }

    public record ContactResponse(String id, String displayName) {
        private static ContactResponse from(ContactSummary source) {
            return new ContactResponse(source.id(), source.displayName());
        }
    }

    public record LastMessageResponse(
            String id,
            Message.Direction direction,
            String preview,
            Message.Status status,
            Instant activityAt) {
        private static LastMessageResponse from(LastMessageSummary source) {
            return new LastMessageResponse(
                    source.messageId(),
                    source.direction(),
                    source.preview(),
                    source.status(),
                    source.activityAt());
        }
    }

    public record MessageResponse(
            String id,
            Message.Direction direction,
            Message.Type type,
            String content,
            Message.Status status,
            Instant providerOccurredAt,
            Instant serverReceivedAt) {
        private static final java.util.Comparator<Message> ORDERING = java.util.Comparator
                .comparing((Message message) -> Optional.ofNullable(message.providerOccurredAt())
                        .orElse(message.serverReceivedAt()))
                .thenComparing(Message::id);

        private static MessageResponse from(Message source) {
            return new MessageResponse(
                    source.id(),
                    source.direction(),
                    source.type(),
                    source.content(),
                    source.status(),
                    source.providerOccurredAt(),
                    source.serverReceivedAt());
        }
    }

    public record PageResponse(int limit, boolean hasMore, String nextCursor) {
        private static PageResponse from(CursorPage<?> page) {
            return new PageResponse(
                    page.limit(), page.hasMore(), page.nextCursor().map(OpaqueCursor::value).orElse(null));
        }
    }
}
