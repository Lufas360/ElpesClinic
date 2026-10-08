package pt.elpesclinic.messaging.inbox;

import java.util.Objects;
import pt.elpesclinic.messaging.domain.ProviderReference;

public record ConversationKey(String clinicId, ProviderReference participantReference) {
    public ConversationKey {
        clinicId = required(clinicId, "clinicId");
        participantReference = Objects.requireNonNull(
                participantReference, "participantReference must not be null");
        if (participantReference.kind() != ProviderReference.Kind.PARTICIPANT) {
            throw new IllegalArgumentException("participantReference has the wrong kind");
        }
    }

    @Override
    public String toString() {
        return "ConversationKey[clinicId=" + clinicId
                + ", namespace=" + participantReference.namespace() + "]";
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
