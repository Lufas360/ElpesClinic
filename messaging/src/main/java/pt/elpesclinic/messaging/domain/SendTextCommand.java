package pt.elpesclinic.messaging.domain;

public record SendTextCommand(
        String connectionId,
        String conversationId,
        String participantId,
        String text,
        String idempotencyKey) {
    public SendTextCommand {
        connectionId = DomainValidation.required(connectionId, "connectionId");
        conversationId = DomainValidation.required(conversationId, "conversationId");
        participantId = DomainValidation.required(participantId, "participantId");
        text = DomainValidation.required(text, "text");
        idempotencyKey = DomainValidation.required(idempotencyKey, "idempotencyKey");
    }

}
