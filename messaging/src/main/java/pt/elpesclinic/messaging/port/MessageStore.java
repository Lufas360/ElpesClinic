package pt.elpesclinic.messaging.port;

import java.util.Optional;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderReference;

public interface MessageStore {
    Optional<Message> findMessage(String messageId);

    Optional<Message> findByProviderReference(ProviderReference providerMessageReference);

    boolean storeInboundIfAbsent(ProviderEvent event, Message message);
}
