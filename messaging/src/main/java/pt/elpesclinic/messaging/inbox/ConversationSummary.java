package pt.elpesclinic.messaging.inbox;

import java.time.Instant;
import java.util.Comparator;
import java.util.Objects;
import java.util.Optional;
import pt.elpesclinic.messaging.domain.Message;

public record ConversationSummary(
        String id,
        ConversationParticipant participant,
        int unreadCount,
        boolean pendingReply,
        Optional<String> assignedStaffId,
        Optional<LastMessageSummary> lastMessage) {
    public static final Comparator<ConversationSummary> ORDERING = Comparator
            .comparing(
                    (ConversationSummary summary) -> summary.lastActivityAt().orElse(null),
                    Comparator.nullsLast(Comparator.reverseOrder()))
            .thenComparing(ConversationSummary::id, Comparator.reverseOrder());

    public ConversationSummary {
        id = required(id, "id");
        participant = Objects.requireNonNull(participant, "participant must not be null");
        if (unreadCount < 0) {
            throw new IllegalArgumentException("unreadCount must not be negative");
        }
        assignedStaffId = Objects.requireNonNull(
                assignedStaffId, "assignedStaffId must not be null");
        assignedStaffId.ifPresent(value -> required(value, "assignedStaffId"));
        lastMessage = Objects.requireNonNull(lastMessage, "lastMessage must not be null");
    }

    public Optional<String> preview() {
        return lastMessage.map(LastMessageSummary::preview);
    }

    public Optional<Message.Status> deliveryStatus() {
        return lastMessage.map(LastMessageSummary::status);
    }

    public Optional<Instant> lastActivityAt() {
        return lastMessage.map(LastMessageSummary::activityAt);
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
