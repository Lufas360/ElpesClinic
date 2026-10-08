package pt.elpesclinic.messaging.inbox;

import java.util.List;
import java.util.Objects;
import java.util.Optional;

public record CursorPage<T>(List<T> items, int limit, Optional<OpaqueCursor> nextCursor) {
    public static final int MAX_LIMIT = 100;

    public CursorPage {
        items = List.copyOf(Objects.requireNonNull(items, "items must not be null"));
        if (limit < 1 || limit > MAX_LIMIT) {
            throw new IllegalArgumentException("limit must be between 1 and " + MAX_LIMIT);
        }
        if (items.size() > limit) {
            throw new IllegalArgumentException("items cannot exceed the requested limit");
        }
        nextCursor = Objects.requireNonNull(nextCursor, "nextCursor must not be null");
    }

    public boolean hasMore() {
        return nextCursor.isPresent();
    }
}
