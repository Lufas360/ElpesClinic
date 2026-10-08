package pt.elpesclinic.messaging.inbox;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.lang.reflect.Modifier;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.ChannelIdentity;
import pt.elpesclinic.messaging.domain.LinkState;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;

class InboxQueryModelTest {
    private static final Instant REFERENCE_TIME = Instant.parse("2026-09-24T10:00:00Z");

    @Test
    void linkedProjectionExposesOnlyTheApprovedContactSummary() {
        var identity = identity(
                "identity-linked",
                "meta",
                "whatsapp",
                "connection-alpha",
                "participant-provider-private",
                "Provider Display Must Not Win",
                "whatsapp:provider-address-private",
                "contact-approved",
                LinkState.LINKED);
        var approved = new ContactSummary("contact-approved", "Approved Fictional Contact");

        var participant = ConversationParticipant.project(
                identity,
                contactId -> contactId.equals(approved.id())
                        ? Optional.of(approved)
                        : Optional.empty());

        assertEquals(MessagingChannel.WHATSAPP, participant.channel());
        assertEquals(LinkState.LINKED, participant.linkState());
        assertEquals("Approved Fictional Contact", participant.displayName());
        assertEquals(Optional.of(approved), participant.contact());
        assertFalse(participant.toString().contains(identity.externalParticipantId()));
        assertFalse(participant.toString().contains(identity.normalizedAddress()));
        assertFalse(participant.toString().contains(identity.providerDisplayName()));
    }

    @Test
    void unlinkedAndNeedsReviewProjectionsNeverResolveOrExposeCandidateContacts() {
        var unlinked = identity(
                "identity-unlinked",
                "meta",
                "instagram",
                "connection-alpha",
                "participant-unlinked-private",
                "Provider Fictional Name",
                "instagram:private-address",
                null,
                LinkState.UNLINKED);
        var needsReview = identity(
                "identity-review",
                "meta",
                "messenger",
                "connection-alpha",
                "participant-review-private",
                null,
                "messenger:private-address",
                null,
                LinkState.NEEDS_REVIEW);
        var unnamedUnlinked = identity(
                "identity-unlinked-unnamed",
                "meta",
                "whatsapp",
                "connection-alpha",
                "participant-unlinked-unnamed-private",
                null,
                null,
                null,
                LinkState.UNLINKED);
        var candidate = new ContactSummary("contact-candidate", "Candidate Must Stay Private");
        var candidateLookups = new AtomicInteger();

        var unlinkedProjection = ConversationParticipant.project(unlinked, ignored -> {
            candidateLookups.incrementAndGet();
            return Optional.of(candidate);
        });
        var reviewProjection = ConversationParticipant.project(needsReview, ignored -> {
            candidateLookups.incrementAndGet();
            return Optional.of(candidate);
        });
        var unnamedProjection = ConversationParticipant.project(unnamedUnlinked, ignored -> {
            candidateLookups.incrementAndGet();
            return Optional.of(candidate);
        });

        assertEquals(0, candidateLookups.get());
        assertEquals(LinkState.UNLINKED, unlinkedProjection.linkState());
        assertEquals("Provider Fictional Name", unlinkedProjection.displayName());
        assertEquals(Optional.empty(), unlinkedProjection.contact());
        assertEquals(LinkState.NEEDS_REVIEW, reviewProjection.linkState());
        assertEquals("Contacto por associar", reviewProjection.displayName());
        assertEquals(Optional.empty(), reviewProjection.contact());
        assertEquals("Contacto por associar", unnamedProjection.displayName());
        assertEquals(Optional.empty(), unnamedProjection.contact());
        assertFalse(reviewProjection.toString().contains(candidate.id()));
        assertFalse(reviewProjection.toString().contains(candidate.displayName()));
        assertFalse(reviewProjection.toString().contains(needsReview.externalParticipantId()));
        assertFalse(reviewProjection.toString().contains(needsReview.normalizedAddress()));
    }

    @Test
    void equalParticipantIdsCannotCollideAcrossClinicProviderChannelOrConnectionNamespaces() {
        var sharedParticipantId = "participant-shared-opaque";
        var baseNamespace =
                new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");
        var base = key("clinic-fictional-alpha", baseNamespace, sharedParticipantId);
        var otherClinic = key("clinic-fictional-beta", baseNamespace, sharedParticipantId);
        var otherProvider = key(
                "clinic-fictional-alpha",
                new ProviderNamespace("mock", MessagingChannel.WHATSAPP, "connection-alpha"),
                sharedParticipantId);
        var otherChannel = key(
                "clinic-fictional-alpha",
                new ProviderNamespace("meta", MessagingChannel.INSTAGRAM, "connection-alpha"),
                sharedParticipantId);
        var otherConnection = key(
                "clinic-fictional-alpha",
                new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-beta"),
                sharedParticipantId);

        assertEquals(
                5,
                Set.of(base, otherClinic, otherProvider, otherChannel, otherConnection).size());
        assertNotEquals(base, otherClinic);
        assertNotEquals(base, otherProvider);
        assertNotEquals(base, otherChannel);
        assertNotEquals(base, otherConnection);
    }

    @Test
    void conversationWithoutMessagesHasNoInventedPreviewStatusOrActivity() {
        var summary = summary(
                "conversation-empty",
                0,
                false,
                Optional.empty(),
                Optional.empty());

        assertEquals(Optional.empty(), summary.lastMessage());
        assertEquals(Optional.empty(), summary.preview());
        assertEquals(Optional.empty(), summary.deliveryStatus());
        assertEquals(Optional.empty(), summary.lastActivityAt());
    }

    @Test
    void unreadPendingAssignmentAndDeliveryStatusRemainIndependentAndImmutable() {
        var failedMessage = new LastMessageSummary(
                "message-failed",
                Message.Direction.OUTBOUND,
                "Fictional failed reply",
                Message.Status.FAILED,
                REFERENCE_TIME);
        var deliveredMessage = new LastMessageSummary(
                "message-delivered",
                Message.Direction.OUTBOUND,
                "Fictional delivered reply",
                Message.Status.DELIVERED,
                REFERENCE_TIME.plusSeconds(60));

        var unreadFailed = summary(
                "conversation-unread-failed",
                7,
                false,
                Optional.empty(),
                Optional.of(failedMessage));
        var assignedPending = summary(
                "conversation-assigned-pending",
                0,
                true,
                Optional.of("staff-fictional-1"),
                Optional.of(deliveredMessage));

        assertEquals(7, unreadFailed.unreadCount());
        assertFalse(unreadFailed.pendingReply());
        assertEquals(Optional.empty(), unreadFailed.assignedStaffId());
        assertEquals(Optional.of(Message.Status.FAILED), unreadFailed.deliveryStatus());

        assertEquals(0, assignedPending.unreadCount());
        assertTrue(assignedPending.pendingReply());
        assertEquals(Optional.of("staff-fictional-1"), assignedPending.assignedStaffId());
        assertEquals(Optional.of(Message.Status.DELIVERED), assignedPending.deliveryStatus());

        assertImmutableValueType(ContactSummary.class);
        assertImmutableValueType(ConversationParticipant.class);
        assertImmutableValueType(LastMessageSummary.class);
        assertImmutableValueType(ConversationSummary.class);
    }

    @Test
    void cursorPageDerivesContinuationStateValidatesInputsAndCopiesItems() {
        var item = summary(
                "conversation-page-item",
                1,
                true,
                Optional.of("staff-fictional-2"),
                Optional.empty());
        var mutableItems = new ArrayList<>(List.of(item));
        var terminalPage = new CursorPage<>(mutableItems, 20, Optional.empty());
        var cursor = new OpaqueCursor("opaque-server-cursor-fictional");
        var continuedPage = new CursorPage<>(List.of(item), 20, Optional.of(cursor));

        mutableItems.clear();

        assertEquals(List.of(item), terminalPage.items());
        assertFalse(terminalPage.hasMore());
        assertEquals(Optional.empty(), terminalPage.nextCursor());
        assertThrows(UnsupportedOperationException.class, () -> terminalPage.items().add(item));
        assertTrue(continuedPage.hasMore());
        assertEquals(Optional.of(cursor), continuedPage.nextCursor());

        assertThrows(
                IllegalArgumentException.class,
                () -> new CursorPage<>(List.of(item), 0, Optional.empty()));
        assertThrows(
                IllegalArgumentException.class,
                () -> new CursorPage<>(
                        List.of(item), CursorPage.MAX_LIMIT + 1, Optional.empty()));
        assertThrows(IllegalArgumentException.class, () -> new OpaqueCursor(" "));
    }

    @Test
    void scopedQueriesValidateIdentifiersLimitsAssignmentsAndCursorBoundaries() {
        var scope = new InboxAccessScope("clinic-fictional-alpha", "staff-fictional-alpha");
        var cursor = new OpaqueCursor("opaque-server-cursor-fictional");
        var conversations = new ConversationQuery(
                scope,
                20,
                Optional.of(cursor),
                Optional.of(MessagingChannel.WHATSAPP),
                true,
                false,
                Optional.of("staff-fictional-assignee"));
        var history = new HistoryQuery(
                scope, "conversation-fictional-alpha", 20, Optional.of(cursor));

        assertEquals(scope, conversations.scope());
        assertEquals(scope, history.scope());
        assertEquals(Optional.of(cursor), conversations.after());
        assertEquals(Optional.of(cursor), history.after());

        assertThrows(IllegalArgumentException.class, () -> new InboxAccessScope(" ", "staff"));
        assertThrows(IllegalArgumentException.class, () -> new InboxAccessScope("clinic", "\u0000"));
        assertThrows(
                IllegalArgumentException.class,
                () -> new ConversationQuery(
                        scope, 0, Optional.empty(), Optional.empty(), false, false, Optional.empty()));
        assertThrows(
                IllegalArgumentException.class,
                () -> new ConversationQuery(
                        scope,
                        CursorPage.MAX_LIMIT + 1,
                        Optional.empty(),
                        Optional.empty(),
                        false,
                        false,
                        Optional.empty()));
        assertThrows(
                IllegalArgumentException.class,
                () -> new ConversationQuery(
                        scope, 20, Optional.empty(), Optional.empty(), false, false, Optional.of(" ")));
        assertThrows(
                IllegalArgumentException.class,
                () -> new HistoryQuery(scope, " ", 20, Optional.empty()));
        assertThrows(
                IllegalArgumentException.class,
                () -> new HistoryQuery(
                        scope, "conversation-fictional-alpha", 0, Optional.empty()));
        assertThrows(
                IllegalArgumentException.class,
                () -> new HistoryQuery(
                        scope,
                        "conversation-fictional-alpha",
                        CursorPage.MAX_LIMIT + 1,
                        Optional.empty()));
        assertThrows(
                IllegalArgumentException.class,
                () -> new OpaqueCursor("x".repeat(OpaqueCursor.MAX_LENGTH + 1)));
        assertThrows(IllegalArgumentException.class, () -> new OpaqueCursor("cursor\u0000value"));
    }

    @Test
    void summaryOrderingUsesDescendingConversationIdToBreakEqualActivityInstants() {
        var older = summary(
                "conversation-z-older",
                0,
                false,
                Optional.empty(),
                Optional.of(lastMessage("older", REFERENCE_TIME.minusSeconds(60))));
        var equalA = summary(
                "conversation-a",
                0,
                false,
                Optional.empty(),
                Optional.of(lastMessage("equal-a", REFERENCE_TIME)));
        var equalB = summary(
                "conversation-b",
                0,
                false,
                Optional.empty(),
                Optional.of(lastMessage("equal-b", REFERENCE_TIME)));
        var noActivity = summary(
                "conversation-z-empty",
                0,
                false,
                Optional.empty(),
                Optional.empty());

        var ordered = List.of(older, equalA, noActivity, equalB).stream()
                .sorted(ConversationSummary.ORDERING)
                .toList();

        assertEquals(List.of(equalB, equalA, older, noActivity), ordered);
    }

    private static ConversationKey key(
            String clinicId, ProviderNamespace namespace, String participantId) {
        return new ConversationKey(
                clinicId, ProviderReference.participant(namespace, participantId));
    }

    private static ConversationSummary summary(
            String conversationId,
            int unreadCount,
            boolean pendingReply,
            Optional<String> assignedStaffId,
            Optional<LastMessageSummary> lastMessage) {
        var identity = identity(
                "identity-" + conversationId,
                "meta",
                "whatsapp",
                "connection-alpha",
                "participant-" + conversationId,
                "Fictional Provider Contact",
                null,
                null,
                LinkState.UNLINKED);
        var participant =
                ConversationParticipant.project(identity, ignored -> Optional.empty());
        return new ConversationSummary(
                conversationId,
                participant,
                unreadCount,
                pendingReply,
                assignedStaffId,
                lastMessage);
    }

    private static LastMessageSummary lastMessage(String suffix, Instant activityAt) {
        return new LastMessageSummary(
                "message-" + suffix,
                Message.Direction.INBOUND,
                "Fictional preview " + suffix,
                Message.Status.RECEIVED,
                activityAt);
    }

    private static ChannelIdentity identity(
            String id,
            String provider,
            String channel,
            String connectionId,
            String externalParticipantId,
            String providerDisplayName,
            String normalizedAddress,
            String contactId,
            LinkState linkState) {
        return new ChannelIdentity(
                id,
                provider,
                channel,
                connectionId,
                externalParticipantId,
                providerDisplayName,
                normalizedAddress,
                contactId,
                linkState,
                REFERENCE_TIME,
                REFERENCE_TIME);
    }

    private static void assertImmutableValueType(Class<?> type) {
        assertTrue(Modifier.isFinal(type.getModifiers()), () -> type.getName() + " must be final");
        assertTrue(
                Arrays.stream(type.getDeclaredFields())
                        .filter(field -> !Modifier.isStatic(field.getModifiers()))
                        .allMatch(field -> Modifier.isFinal(field.getModifiers())),
                () -> type.getName() + " must have only final instance state");
        assertFalse(
                Arrays.stream(type.getMethods())
                        .map(method -> method.getName())
                        .anyMatch(name -> name.startsWith("set")),
                () -> type.getName() + " must not expose mutators");
    }
}
