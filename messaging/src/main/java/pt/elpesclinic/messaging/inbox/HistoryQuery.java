package pt.elpesclinic.messaging.inbox;

import java.util.Objects;
import java.util.Optional;

public record HistoryQuery(
        InboxAccessScope scope,
        String conversationId,
        int limit,
        Optional<OpaqueCursor> after) {
    public HistoryQuery {
        scope = Objects.requireNonNull(scope, "scope must not be null");
        conversationId = required(conversationId, "conversationId");
        if (limit < 1 || limit > CursorPage.MAX_LIMIT) {
            throw new IllegalArgumentException("limit is outside the supported range");
        }
        after = Objects.requireNonNull(after, "after must not be null");
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
