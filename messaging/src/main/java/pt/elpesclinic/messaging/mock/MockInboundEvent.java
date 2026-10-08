package pt.elpesclinic.messaging.mock;

import java.time.Instant;
import java.util.Objects;

public record MockInboundEvent(
        String eventId,
        String providerMessageId,
        String participantId,
        String conversationId,
        String content,
        Instant providerOccurredAt,
        ContentType contentType,
        boolean selfEcho) {
    public MockInboundEvent {
        eventId = required(eventId, "eventId");
        providerMessageId = required(providerMessageId, "providerMessageId");
        participantId = required(participantId, "participantId");
        conversationId = required(conversationId, "conversationId");
        content = required(content, "content");
        providerOccurredAt = Objects.requireNonNull(
                providerOccurredAt, "providerOccurredAt must not be null");
        contentType = Objects.requireNonNull(contentType, "contentType must not be null");
        if (selfEcho && contentType != ContentType.TEXT) {
            throw new IllegalArgumentException("Only text events can be self-echoes");
        }
    }

    public static MockInboundEvent text(
            String eventId,
            String providerMessageId,
            String participantId,
            String conversationId,
            String content,
            Instant providerOccurredAt) {
        return new MockInboundEvent(
                eventId,
                providerMessageId,
                participantId,
                conversationId,
                content,
                providerOccurredAt,
                ContentType.TEXT,
                false);
    }

    public static MockInboundEvent unsupported(
            String eventId,
            String providerMessageId,
            String participantId,
            String conversationId,
            String content,
            Instant providerOccurredAt) {
        return new MockInboundEvent(
                eventId,
                providerMessageId,
                participantId,
                conversationId,
                content,
                providerOccurredAt,
                ContentType.UNSUPPORTED,
                false);
    }

    public static MockInboundEvent selfEchoText(
            String eventId,
            String providerMessageId,
            String participantId,
            String conversationId,
            String content,
            Instant providerOccurredAt) {
        return new MockInboundEvent(
                eventId,
                providerMessageId,
                participantId,
                conversationId,
                content,
                providerOccurredAt,
                ContentType.TEXT,
                true);
    }

    public enum ContentType {
        TEXT,
        UNSUPPORTED
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
