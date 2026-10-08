package pt.elpesclinic.messaging.webhook;

import java.time.Instant;
import java.util.Objects;

public record WebhookMember(
        String assetId,
        String memberId,
        String messageId,
        String conversationId,
        String providerMessageId,
        String participantId,
        String content,
        Instant providerOccurredAt) {
    public WebhookMember {
        assetId = required(assetId, "assetId");
        memberId = required(memberId, "memberId");
        messageId = required(messageId, "messageId");
        conversationId = required(conversationId, "conversationId");
        providerMessageId = required(providerMessageId, "providerMessageId");
        participantId = required(participantId, "participantId");
        content = required(content, "content");
        providerOccurredAt =
                Objects.requireNonNull(providerOccurredAt, "providerOccurredAt must not be null");
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank()) {
            throw new IllegalArgumentException(field + " must not be blank");
        }
        return checked;
    }
}
