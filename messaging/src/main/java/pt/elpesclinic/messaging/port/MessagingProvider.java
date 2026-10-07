package pt.elpesclinic.messaging.port;

import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.domain.SendTextCommand;

public interface MessagingProvider {
    String provider();

    MessagingChannel channel();

    SendOutcome sendText(SendTextCommand command);
}
