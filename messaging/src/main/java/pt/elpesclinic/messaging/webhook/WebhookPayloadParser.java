package pt.elpesclinic.messaging.webhook;

@FunctionalInterface
public interface WebhookPayloadParser {
    WebhookParseResult parse(byte[] rawBody);
}
