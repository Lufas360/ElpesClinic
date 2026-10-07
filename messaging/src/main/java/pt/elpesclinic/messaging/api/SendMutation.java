package pt.elpesclinic.messaging.api;

import java.util.Objects;

public record SendMutation(String conversationId, String text, String idempotencyKey) {
    public SendMutation {
        conversationId = Objects.requireNonNull(conversationId, "conversationId must not be null");
        text = Objects.requireNonNull(text, "text must not be null");
        idempotencyKey = Objects.requireNonNull(idempotencyKey, "idempotencyKey must not be null");
    }
}
