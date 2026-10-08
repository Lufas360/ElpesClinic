package pt.elpesclinic.messaging.webhook;

public final class InvalidWebhookPayloadException extends RuntimeException {
    public InvalidWebhookPayloadException() {
        super("Invalid Meta webhook payload");
    }
}
