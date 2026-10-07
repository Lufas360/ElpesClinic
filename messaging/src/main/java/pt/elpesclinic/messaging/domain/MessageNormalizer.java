package pt.elpesclinic.messaging.domain;

public final class MessageNormalizer {
    private MessageNormalizer() {}

    public static Message normalizeInboundText(
            String messageId, String conversationId, ProviderEvent event) {
        if (event == null) {
            throw new NullPointerException("event must not be null");
        }
        return new Message(
                messageId,
                conversationId,
                event.namespace(),
                event.eventReference(),
                event.messageReference(),
                event.participantReference(),
                Message.Direction.INBOUND,
                Message.Type.TEXT,
                event.content(),
                Message.Status.RECEIVED,
                event.providerOccurredAt(),
                event.serverReceivedAt());
    }
}
