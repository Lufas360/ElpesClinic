package pt.elpesclinic.messaging.webhook;

public final class RetryableWebhookException extends RuntimeException {
    public RetryableWebhookException(String message) {
        super(message);
    }

    public RetryableWebhookException(String message, Throwable cause) {
        super(message, cause);
    }
}
