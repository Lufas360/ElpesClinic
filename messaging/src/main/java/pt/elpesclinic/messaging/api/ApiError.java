package pt.elpesclinic.messaging.api;

import java.util.Objects;

public record ApiError(String code, OutcomeState outcomeState) {
    public ApiError {
        code = Objects.requireNonNull(code, "code must not be null");
    }

    public ApiError(String code) {
        this(code, null);
    }

    public static ApiError ambiguous(String code) {
        return new ApiError(code, OutcomeState.UNKNOWN);
    }

    public enum OutcomeState {
        UNKNOWN
    }
}
