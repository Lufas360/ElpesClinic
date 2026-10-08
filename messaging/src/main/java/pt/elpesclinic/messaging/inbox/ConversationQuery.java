package pt.elpesclinic.messaging.inbox;

import java.util.Objects;
import java.util.Optional;
import pt.elpesclinic.messaging.domain.MessagingChannel;

public record ConversationQuery(
        InboxAccessScope scope,
        int limit,
        Optional<OpaqueCursor> after,
        Optional<MessagingChannel> channel,
        boolean unreadOnly,
        boolean pendingOnly,
        Optional<String> assignedStaffId) {
    public ConversationQuery {
        scope = Objects.requireNonNull(scope, "scope must not be null");
        if (limit < 1 || limit > CursorPage.MAX_LIMIT) {
            throw new IllegalArgumentException("limit is outside the supported range");
        }
        after = Objects.requireNonNull(after, "after must not be null");
        channel = Objects.requireNonNull(channel, "channel must not be null");
        assignedStaffId = Objects.requireNonNull(
                assignedStaffId, "assignedStaffId must not be null");
        assignedStaffId.ifPresent(value -> {
            if (value.isBlank() || value.indexOf('\u0000') >= 0) {
                throw new IllegalArgumentException("assignedStaffId is invalid");
            }
        });
    }
}
