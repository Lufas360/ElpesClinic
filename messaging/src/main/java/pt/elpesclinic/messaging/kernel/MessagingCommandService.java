package pt.elpesclinic.messaging.kernel;

import java.util.Objects;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.domain.SendTextCommand;

public final class MessagingCommandService {
    private final ProviderRegistry providers;

    public MessagingCommandService(ProviderRegistry providers) {
        this.providers = Objects.requireNonNull(providers, "providers must not be null");
    }

    public SendOutcome sendText(ChannelConnection connection, SendTextCommand command) {
        Objects.requireNonNull(connection, "connection must not be null");
        Objects.requireNonNull(command, "command must not be null");
        if (!connection.id().equals(command.connectionId())) {
            throw new IllegalArgumentException("Command connection does not match loaded connection");
        }
        if (!connection.capabilities().contains(MessagingCapability.TEXT)) {
            return SendOutcome.unsupported(MessagingCapability.TEXT);
        }
        return Objects.requireNonNull(
                providers.resolve(connection).sendText(command),
                "provider outcome must not be null");
    }
}
