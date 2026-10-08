package pt.elpesclinic.messaging.inbox;

import java.util.Locale;
import java.util.Objects;
import java.util.Optional;
import java.util.function.Function;
import pt.elpesclinic.messaging.domain.ChannelIdentity;
import pt.elpesclinic.messaging.domain.LinkState;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderNamespace;

public record ConversationParticipant(
        String identityId,
        ProviderNamespace namespace,
        String displayName,
        LinkState linkState,
        Optional<ContactSummary> contact) {
    private static final String UNLINKED_FALLBACK = "Contacto por associar";

    public ConversationParticipant {
        identityId = required(identityId, "identityId");
        namespace = Objects.requireNonNull(namespace, "namespace must not be null");
        displayName = required(displayName, "displayName");
        linkState = Objects.requireNonNull(linkState, "linkState must not be null");
        contact = Objects.requireNonNull(contact, "contact must not be null");
        if ((linkState == LinkState.LINKED) != contact.isPresent()) {
            throw new IllegalArgumentException("Only a linked participant may expose a contact");
        }
    }

    public static ConversationParticipant project(
            ChannelIdentity identity,
            Function<String, Optional<ContactSummary>> contactResolver) {
        var checked = Objects.requireNonNull(identity, "identity must not be null");
        var resolver = Objects.requireNonNull(contactResolver, "contactResolver must not be null");
        var namespace = new ProviderNamespace(
                checked.provider(), channel(checked.channel()), checked.connectionId());
        if (checked.linkState() != LinkState.LINKED) {
            var fallback = checked.providerDisplayName() == null
                    ? UNLINKED_FALLBACK
                    : checked.providerDisplayName();
            return new ConversationParticipant(
                    checked.id(), namespace, fallback, checked.linkState(), Optional.empty());
        }

        var contact = Objects.requireNonNull(
                        resolver.apply(checked.contactId()), "contactResolver result must not be null")
                .orElseThrow(() -> new IllegalArgumentException("Linked contact was not found"));
        if (!contact.id().equals(checked.contactId())) {
            throw new IllegalArgumentException("Contact resolver returned a different contact");
        }
        return new ConversationParticipant(
                checked.id(), namespace, contact.displayName(), checked.linkState(), Optional.of(contact));
    }

    public MessagingChannel channel() {
        return namespace.channel();
    }

    @Override
    public String toString() {
        return "ConversationParticipant[identityId=" + identityId
                + ", namespace=" + namespace
                + ", linkState=" + linkState
                + ", contactId=" + contact.map(ContactSummary::id).orElse(null)
                + "]";
    }

    private static MessagingChannel channel(String value) {
        try {
            return MessagingChannel.valueOf(value.toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException error) {
            throw new IllegalArgumentException("Unsupported messaging channel", error);
        }
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
