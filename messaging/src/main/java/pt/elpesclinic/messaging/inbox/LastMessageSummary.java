package pt.elpesclinic.messaging.inbox;

import java.time.Instant;
import java.util.Objects;
import pt.elpesclinic.messaging.domain.Message;

public record LastMessageSummary(
        String messageId,
        Message.Direction direction,
        String preview,
        Message.Status status,
        Instant activityAt) {
    public static final int MAX_PREVIEW_LENGTH = 280;

    public LastMessageSummary {
        messageId = required(messageId, "messageId", 512);
        direction = Objects.requireNonNull(direction, "direction must not be null");
        preview = required(preview, "preview", MAX_PREVIEW_LENGTH);
        status = Objects.requireNonNull(status, "status must not be null");
        activityAt = Objects.requireNonNull(activityAt, "activityAt must not be null");
    }

    private static String required(String value, String field, int maxLength) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.length() > maxLength || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " is invalid");
        }
        return checked;
    }
}
