package pt.elpesclinic.messaging.domain;

public record SendTextCommand(
        String connectionId, String participantId, String text, String idempotencyKey) {
    public SendTextCommand {
        connectionId = DomainValidation.required(connectionId, "connectionId");
        participantId = DomainValidation.required(participantId, "participantId");
        text = DomainValidation.required(text, "text");
        idempotencyKey = DomainValidation.required(idempotencyKey, "idempotencyKey");
    }
}
