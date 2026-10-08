package pt.elpesclinic.messaging.webhook;

import java.util.Objects;

public record WebhookHandlingResult(Status status, String code) {
    public WebhookHandlingResult {
        status = Objects.requireNonNull(status, "status must not be null");
        code = Objects.requireNonNull(code, "code must not be null");
    }

    public enum Status {
        REJECTED,
        IGNORED_UNKNOWN_ASSET,
        RETRYABLE_FAILURE,
        ACCEPTED
    }
}
