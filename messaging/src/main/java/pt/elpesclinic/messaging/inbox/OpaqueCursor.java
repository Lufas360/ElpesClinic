package pt.elpesclinic.messaging.inbox;

import java.util.Objects;

public record OpaqueCursor(String value) {
    public static final int MAX_LENGTH = 4096;

    public OpaqueCursor {
        value = Objects.requireNonNull(value, "value must not be null");
        if (value.isBlank() || value.length() > MAX_LENGTH || value.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException("value is not a valid opaque cursor");
        }
    }

    @Override
    public String toString() {
        return "OpaqueCursor[redacted]";
    }
}
