package pt.elpesclinic.messaging.inbox;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.ChannelIdentity;
import pt.elpesclinic.messaging.domain.LinkState;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.domain.SendTextCommand;
import pt.elpesclinic.messaging.domain.WhatsAppReplyPolicy;
import pt.elpesclinic.messaging.mock.MockInboundEvent;
import pt.elpesclinic.messaging.mock.MockMessagingProvider;

/** In-memory integration seam used to prove the provider-neutral inbox contract. */
public final class MockInboxFacade implements InboxQueryPort {
    private static final Comparator<Message> MESSAGE_ORDERING = Comparator
            .comparing((Message message) -> Optional.ofNullable(message.providerOccurredAt())
                    .orElse(message.serverReceivedAt()))
            .thenComparing(Message::id);

    private final String clinicId;
    private final ChannelConnection connection;
    private final MockMessagingProvider provider;
    private final Clock clock;
    private final Map<String, ConversationState> conversations = new LinkedHashMap<>();
    private final Map<String, String> conversationIdByParticipant = new LinkedHashMap<>();
    private final Map<String, Message> messagesById = new LinkedHashMap<>();
    private final Map<String, SendRecord> sendsByIdempotencyKey = new LinkedHashMap<>();
    private final Map<String, Boolean> recipientOptOutByConversation = new LinkedHashMap<>();
    private final Map<String, ConversationCursor> conversationCursors = new LinkedHashMap<>();
    private final Map<String, HistoryCursor> historyCursors = new LinkedHashMap<>();
    private boolean connected = true;
    private long localMessageSequence;
    private long cursorSequence;

    public MockInboxFacade(
            String clinicId,
            ChannelConnection connection,
            MockMessagingProvider provider,
            Clock clock) {
        this.clinicId = required(clinicId, "clinicId");
        this.connection = Objects.requireNonNull(connection, "connection must not be null");
        this.provider = Objects.requireNonNull(provider, "provider must not be null");
        this.clock = Objects.requireNonNull(clock, "clock must not be null");
        var connectionNamespace = new ProviderNamespace(
                connection.provider(), connection.channel(), connection.id());
        if (!connectionNamespace.equals(provider.namespace())) {
            throw new IllegalArgumentException("Connection and provider do not match");
        }
    }

    public synchronized Message receive(MockInboundEvent event) {
        var checked = Objects.requireNonNull(event, "event must not be null");
        var existingConversation = conversationIdByParticipant.get(checked.participantId());
        if (existingConversation != null
                && !existingConversation.equals(checked.conversationId())) {
            throw new IllegalArgumentException("Participant is already bound to another conversation");
        }
        var existingState = conversations.get(checked.conversationId());
        if (existingState != null
                && !existingState.identity.externalParticipantId().equals(checked.participantId())) {
            throw new IllegalArgumentException("Conversation belongs to another participant");
        }

        var message = provider.receive(checked);
        var wasKnown = messagesById.containsKey(message.id());
        synchronizeProviderMessages();
        if (message.direction() == Message.Direction.OUTBOUND) {
            return messagesById.get(message.id());
        }

        var state = conversations.computeIfAbsent(
                message.conversationId(),
                ignored -> newConversation(checked.participantId(), message.conversationId()));
        conversationIdByParticipant.putIfAbsent(checked.participantId(), message.conversationId());
        if (!state.identity.externalParticipantId().equals(checked.participantId())) {
            throw new IllegalArgumentException("Conversation belongs to another participant");
        }
        if (!wasKnown) {
            state.unreadCount++;
            state.inboundRevision++;
        }
        return messagesById.get(message.id());
    }

    public synchronized SendOutcome sendText(
            InboxAccessScope scope,
            String conversationId,
            String text,
            String idempotencyKey) {
        return sendReply(
                scope,
                conversationId,
                text,
                idempotencyKey,
                WhatsAppReplyPolicy.Reply.FREE_TEXT);
    }

    /**
     * Simulates an already approved WhatsApp template; it does not validate a Meta template.
     */
    public synchronized SendOutcome sendApprovedTemplate(
            InboxAccessScope scope,
            String conversationId,
            String text,
            String idempotencyKey) {
        return sendReply(
                scope,
                conversationId,
                text,
                idempotencyKey,
                WhatsAppReplyPolicy.Reply.APPROVED_TEMPLATE);
    }

    synchronized void setRecipientOptedOut(String conversationId, boolean optedOut) {
        var checkedConversationId = required(conversationId, "conversationId");
        if (!conversations.containsKey(checkedConversationId)) {
            throw new IllegalArgumentException("Conversation not found");
        }
        recipientOptOutByConversation.put(checkedConversationId, optedOut);
    }

    private SendOutcome sendReply(
            InboxAccessScope scope,
            String conversationId,
            String text,
            String idempotencyKey,
            WhatsAppReplyPolicy.Reply reply) {
        requireScope(scope);
        var checkedConversationId = required(conversationId, "conversationId");
        var checkedText = required(text, "text");
        var checkedKey = required(idempotencyKey, "idempotencyKey");
        var checkedReply = Objects.requireNonNull(reply, "reply must not be null");
        var existing = sendsByIdempotencyKey.get(checkedKey);
        if (existing != null) {
            if (existing.conversationId.equals(checkedConversationId)
                    && existing.text.equals(checkedText)
                    && existing.reply == checkedReply) {
                return existing.outcome;
            }
            return SendOutcome.rejected("IDEMPOTENCY_CONFLICT");
        }
        var state = conversations.get(checkedConversationId);
        if (state == null) {
            return SendOutcome.rejected("CONVERSATION_NOT_FOUND");
        }

        if (connection.channel() == pt.elpesclinic.messaging.domain.MessagingChannel.WHATSAPP) {
            var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                    lastInboundReplyAt(checkedConversationId),
                    recipientOptOutByConversation.getOrDefault(checkedConversationId, false),
                    checkedReply,
                    clock.instant()));
            if (decision == WhatsAppReplyPolicy.Decision.OPTED_OUT) {
                return recordLocalFailure(
                        state,
                        checkedConversationId,
                        checkedText,
                        checkedKey,
                        checkedReply,
                        "OPTED_OUT");
            }
            if (decision == WhatsAppReplyPolicy.Decision.TEMPLATE_REQUIRED) {
                return recordLocalFailure(
                        state,
                        checkedConversationId,
                        checkedText,
                        checkedKey,
                        checkedReply,
                        "TEMPLATE_REQUIRED");
            }
        }

        if (!connection.capabilities().contains(MessagingCapability.TEXT)) {
            var outcome = SendOutcome.unsupported(MessagingCapability.TEXT);
            sendsByIdempotencyKey.put(
                    checkedKey, new SendRecord(checkedConversationId, checkedText, checkedReply, outcome));
            return outcome;
        }
        if (checkedReply == WhatsAppReplyPolicy.Reply.APPROVED_TEMPLATE
                && !connection.capabilities().contains(MessagingCapability.TEMPLATES)) {
            var outcome = SendOutcome.unsupported(MessagingCapability.TEMPLATES);
            sendsByIdempotencyKey.put(
                    checkedKey, new SendRecord(checkedConversationId, checkedText, checkedReply, outcome));
            return outcome;
        }
        if (!connected) {
            return recordLocalFailure(
                    state,
                    checkedConversationId,
                    checkedText,
                    checkedKey,
                    checkedReply,
                    "PROVIDER_DISCONNECTED");
        }

        var outcome = provider.sendText(new SendTextCommand(
                connection.id(),
                checkedConversationId,
                state.identity.externalParticipantId(),
                checkedText,
                checkedKey));
        synchronizeProviderMessages();
        sendsByIdempotencyKey.put(
                checkedKey, new SendRecord(checkedConversationId, checkedText, checkedReply, outcome));
        if (outcome.providerMessageId() != null) {
            state.attemptRevisionByProviderMessageId.put(
                    outcome.providerMessageId(), state.inboundRevision);
        }
        return outcome;
    }

    public synchronized boolean reconcileStatus(
            String providerMessageId,
            Message.Status status,
            Instant providerOccurredAt) {
        var changed = provider.applyStatusEvent(providerMessageId, status, providerOccurredAt);
        synchronizeProviderMessages();
        return changed;
    }

    public synchronized void refreshIdentity(
            ChannelIdentity identity, Optional<ContactSummary> approvedContact) {
        var checked = Objects.requireNonNull(identity, "identity must not be null");
        var contact = Objects.requireNonNull(
                approvedContact, "approvedContact must not be null");
        var state = conversations.values().stream()
                .filter(candidate -> candidate.identity.id().equals(checked.id()))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("Channel identity not found"));
        if (!state.identity.namespaceKey().equals(checked.namespaceKey())) {
            throw new IllegalArgumentException("Identity namespace cannot change");
        }
        if ((checked.linkState() == LinkState.LINKED) != contact.isPresent()) {
            throw new IllegalArgumentException("Approved contact does not match link state");
        }
        if (contact.isPresent() && !contact.orElseThrow().id().equals(checked.contactId())) {
            throw new IllegalArgumentException("Approved contact does not match identity");
        }
        state.identity = checked;
        state.contact = contact;
    }

    public synchronized void setConnected(boolean connected) {
        this.connected = connected;
    }

    @Override
    public synchronized CursorPage<ConversationSummary> listConversations(ConversationQuery query) {
        var checked = Objects.requireNonNull(query, "query must not be null");
        List<String> orderedIds;
        int offset;
        if (checked.after().isPresent()) {
            var binding = conversationCursors.get(checked.after().orElseThrow().value());
            if (binding == null || !binding.matches(checked)) {
                throw new InvalidCursorException();
            }
            requireScope(checked.scope());
            orderedIds = binding.conversationIds;
            offset = binding.offset;
        } else {
            requireScope(checked.scope());
            orderedIds = conversations.values().stream()
                    .map(this::summary)
                    .filter(summary -> checked.channel().isEmpty()
                            || checked.channel().orElseThrow() == summary.participant().channel())
                    .filter(summary -> !checked.unreadOnly() || summary.unreadCount() > 0)
                    .filter(summary -> !checked.pendingOnly() || summary.pendingReply())
                    .filter(summary -> checked.assignedStaffId().isEmpty()
                            || checked.assignedStaffId().equals(summary.assignedStaffId()))
                    .sorted(ConversationSummary.ORDERING)
                    .map(ConversationSummary::id)
                    .toList();
            offset = 0;
        }
        var pageIds = slice(orderedIds, offset, checked.limit());
        var items = pageIds.stream()
                .map(conversations::get)
                .filter(Objects::nonNull)
                .map(this::summary)
                .toList();
        var nextOffset = offset + pageIds.size();
        var next = nextOffset < orderedIds.size()
                ? Optional.of(storeConversationCursor(checked, orderedIds, nextOffset))
                : Optional.<OpaqueCursor>empty();
        return new CursorPage<>(items, checked.limit(), next);
    }

    @Override
    public synchronized Optional<ConversationSummary> findConversation(
            InboxAccessScope scope, String conversationId) {
        if (!hasScope(scope)) {
            return Optional.empty();
        }
        return Optional.ofNullable(conversations.get(conversationId)).map(this::summary);
    }

    @Override
    public synchronized void validateCursor(HistoryQuery query) {
        var checked = Objects.requireNonNull(query, "query must not be null");
        if (checked.after().isEmpty()) {
            return;
        }
        var binding = historyCursors.get(checked.after().orElseThrow().value());
        if (binding == null || !binding.matches(checked)) {
            throw new InvalidCursorException();
        }
        requireScope(checked.scope());
    }

    @Override
    public synchronized CursorPage<Message> listMessages(HistoryQuery query) {
        var checked = Objects.requireNonNull(query, "query must not be null");
        validateCursor(checked);
        requireScope(checked.scope());
        List<String> orderedIds;
        int offset;
        if (checked.after().isPresent()) {
            var binding = historyCursors.get(checked.after().orElseThrow().value());
            orderedIds = binding.messageIds;
            offset = binding.offset;
        } else {
            orderedIds = messagesById.values().stream()
                    .filter(message -> message.conversationId().equals(checked.conversationId()))
                    .sorted(MESSAGE_ORDERING)
                    .map(Message::id)
                    .toList();
            offset = 0;
        }
        var pageIds = slice(orderedIds, offset, checked.limit());
        var items = pageIds.stream().map(messagesById::get).filter(Objects::nonNull).toList();
        var nextOffset = offset + pageIds.size();
        var next = nextOffset < orderedIds.size()
                ? Optional.of(storeHistoryCursor(checked, orderedIds, nextOffset))
                : Optional.<OpaqueCursor>empty();
        return new CursorPage<>(items, checked.limit(), next);
    }

    private ConversationState newConversation(String participantId, String conversationId) {
        var now = clock.instant();
        var identity = ChannelIdentity.unlinked(
                stableId("identity", participantId),
                connection.provider(),
                connection.channel().name().toLowerCase(java.util.Locale.ROOT),
                connection.id(),
                participantId,
                null,
                null,
                now);
        return new ConversationState(conversationId, identity);
    }

    private ConversationSummary summary(ConversationState state) {
        var participant = ConversationParticipant.project(
                state.identity,
                contactId -> state.contact.filter(contact -> contact.id().equals(contactId)));
        var lastMessage = messagesById.values().stream()
                .filter(message -> message.conversationId().equals(state.conversationId))
                .max(MESSAGE_ORDERING)
                .map(message -> new LastMessageSummary(
                        message.id(),
                        message.direction(),
                        preview(message.content()),
                        message.status(),
                        Optional.ofNullable(message.providerOccurredAt())
                                .orElse(message.serverReceivedAt())));
        return new ConversationSummary(
                state.conversationId,
                participant,
                state.unreadCount,
                pendingReply(state),
                Optional.empty(),
                lastMessage);
    }

    private boolean pendingReply(ConversationState state) {
        if (state.inboundRevision == 0) {
            return false;
        }
        return messagesById.values().stream()
                .filter(message -> message.conversationId().equals(state.conversationId))
                .filter(message -> message.direction() == Message.Direction.OUTBOUND)
                .filter(MockInboxFacade::isConfirmedReply)
                .noneMatch(message -> coversCurrentInbound(state, message));
    }

    private static boolean isConfirmedReply(Message message) {
        return switch (message.status()) {
            case ACCEPTED, SENT, DELIVERED, READ -> true;
            case RECEIVED, PENDING, FAILED, UNKNOWN -> false;
        };
    }

    private static boolean coversCurrentInbound(ConversationState state, Message message) {
        if (message.providerMessageReference() == null) {
            return false;
        }
        var coveredRevision = state.attemptRevisionByProviderMessageId
                .get(message.providerMessageReference().externalId());
        return coveredRevision != null && coveredRevision >= state.inboundRevision;
    }

    private Message localFailedMessage(
            ConversationState state, String messageId, String conversationId, String text) {
        return new Message(
                messageId,
                conversationId,
                state.identityNamespace(),
                null,
                null,
                ProviderReference.participant(
                        state.identityNamespace(), state.identity.externalParticipantId()),
                Message.Direction.OUTBOUND,
                Message.Type.TEXT,
                text,
                Message.Status.FAILED,
                null,
                clock.instant());
    }

    private SendOutcome recordLocalFailure(
            ConversationState state,
            String conversationId,
            String text,
            String idempotencyKey,
            WhatsAppReplyPolicy.Reply reply,
            String code) {
        var outcome = SendOutcome.rejected(code);
        var messageId = localFailureId(idempotencyKey);
        messagesById.put(
                messageId,
                localFailedMessage(state, messageId, conversationId, text));
        sendsByIdempotencyKey.put(
                idempotencyKey,
                new SendRecord(conversationId, text, reply, outcome));
        return outcome;
    }

    private Optional<Instant> lastInboundReplyAt(String conversationId) {
        return messagesById.values().stream()
                .filter(message -> message.conversationId().equals(conversationId))
                .filter(message -> message.direction() == Message.Direction.INBOUND)
                .map(message -> Optional.ofNullable(message.providerOccurredAt())
                        .orElse(message.serverReceivedAt()))
                .max(Comparator.naturalOrder());
    }

    private String localFailureId(String key) {
        return stableId("local-outbound", key + "\0" + localMessageSequence++);
    }

    private void synchronizeProviderMessages() {
        for (var message : provider.messages()) {
            messagesById.put(message.id(), message);
        }
    }

    private OpaqueCursor storeConversationCursor(
            ConversationQuery query, List<String> ids, int offset) {
        var cursor = new OpaqueCursor("mock-conversations-" + ++cursorSequence);
        conversationCursors.put(
                cursor.value(), new ConversationCursor(query, List.copyOf(ids), offset));
        return cursor;
    }

    private OpaqueCursor storeHistoryCursor(HistoryQuery query, List<String> ids, int offset) {
        var cursor = new OpaqueCursor("mock-history-" + ++cursorSequence);
        historyCursors.put(cursor.value(), new HistoryCursor(query, List.copyOf(ids), offset));
        return cursor;
    }

    private void requireScope(InboxAccessScope scope) {
        if (!hasScope(scope)) {
            throw new SecurityException("Inbox access scope is not authorized");
        }
    }

    private boolean hasScope(InboxAccessScope scope) {
        return scope != null && clinicId.equals(scope.clinicId());
    }

    private String stableId(String prefix, String value) {
        try {
            var digest = MessageDigest.getInstance("SHA-256");
            digest.update(clinicId.getBytes(StandardCharsets.UTF_8));
            digest.update((byte) 0);
            digest.update(connection.id().getBytes(StandardCharsets.UTF_8));
            digest.update((byte) 0);
            digest.update(value.getBytes(StandardCharsets.UTF_8));
            return prefix + "-" + HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException("SHA-256 is unavailable", error);
        }
    }

    private static <T> List<T> slice(List<T> source, int offset, int limit) {
        var end = Math.min(source.size(), offset + limit);
        return offset >= source.size() ? List.of() : source.subList(offset, end);
    }

    private static String preview(String content) {
        return content.length() <= LastMessageSummary.MAX_PREVIEW_LENGTH
                ? content
                : content.substring(0, LastMessageSummary.MAX_PREVIEW_LENGTH);
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\0') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }

    private static final class ConversationState {
        private final String conversationId;
        private ChannelIdentity identity;
        private Optional<ContactSummary> contact = Optional.empty();
        private int unreadCount;
        private long inboundRevision;
        private final Map<String, Long> attemptRevisionByProviderMessageId = new LinkedHashMap<>();

        private ConversationState(String conversationId, ChannelIdentity identity) {
            this.conversationId = conversationId;
            this.identity = identity;
        }

        private ProviderNamespace identityNamespace() {
            return new ProviderNamespace(
                    identity.provider(),
                    pt.elpesclinic.messaging.domain.MessagingChannel.valueOf(
                            identity.channel().toUpperCase(java.util.Locale.ROOT)),
                    identity.connectionId());
        }
    }

    private record SendRecord(
            String conversationId,
            String text,
            WhatsAppReplyPolicy.Reply reply,
            SendOutcome outcome) {}

    private record ConversationCursor(
            InboxAccessScope scope,
            int limit,
            Optional<pt.elpesclinic.messaging.domain.MessagingChannel> channel,
            boolean unreadOnly,
            boolean pendingOnly,
            Optional<String> assignedStaffId,
            List<String> conversationIds,
            int offset) {
        private ConversationCursor(ConversationQuery query, List<String> ids, int offset) {
            this(
                    query.scope(),
                    query.limit(),
                    query.channel(),
                    query.unreadOnly(),
                    query.pendingOnly(),
                    query.assignedStaffId(),
                    ids,
                    offset);
        }

        private boolean matches(ConversationQuery query) {
            return scope.equals(query.scope())
                    && limit == query.limit()
                    && channel.equals(query.channel())
                    && unreadOnly == query.unreadOnly()
                    && pendingOnly == query.pendingOnly()
                    && assignedStaffId.equals(query.assignedStaffId());
        }
    }

    private record HistoryCursor(
            InboxAccessScope scope,
            String conversationId,
            int limit,
            List<String> messageIds,
            int offset) {
        private HistoryCursor(HistoryQuery query, List<String> ids, int offset) {
            this(query.scope(), query.conversationId(), query.limit(), ids, offset);
        }

        private boolean matches(HistoryQuery query) {
            return scope.equals(query.scope())
                    && conversationId.equals(query.conversationId())
                    && limit == query.limit();
        }
    }
}
