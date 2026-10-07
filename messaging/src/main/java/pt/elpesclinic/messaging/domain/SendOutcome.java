package pt.elpesclinic.messaging.domain;

public record SendOutcome(
        Disposition disposition,
        String code,
        String providerMessageId,
        Message.Status messageStatus) {

    public SendOutcome {
        if (disposition == null || messageStatus == null) {
            throw new NullPointerException("disposition and messageStatus must not be null");
        }
        code = DomainValidation.required(code, "code");
        providerMessageId = DomainValidation.optional(providerMessageId, "providerMessageId");
        if (disposition == Disposition.ACCEPTED && providerMessageId == null) {
            throw new IllegalArgumentException("An accepted send requires a provider message ID");
        }
        var requiredStatus = switch (disposition) {
            case ACCEPTED -> Message.Status.ACCEPTED;
            case REJECTED, UNSUPPORTED -> Message.Status.FAILED;
            case UNKNOWN -> Message.Status.UNKNOWN;
        };
        if (messageStatus != requiredStatus) {
            throw new IllegalArgumentException(
                    "Send disposition and message status contradict each other");
        }
    }

    public static SendOutcome accepted(String providerMessageId) {
        return new SendOutcome(
                Disposition.ACCEPTED,
                "PROVIDER_ACCEPTED",
                providerMessageId,
                Message.Status.ACCEPTED);
    }

    public static SendOutcome rejected(String code) {
        return new SendOutcome(Disposition.REJECTED, code, null, Message.Status.FAILED);
    }

    public static SendOutcome unknown(String code) {
        return new SendOutcome(Disposition.UNKNOWN, code, null, Message.Status.UNKNOWN);
    }

    public static SendOutcome unsupported(MessagingCapability capability) {
        if (capability == null) {
            throw new NullPointerException("capability must not be null");
        }
        return new SendOutcome(
                Disposition.UNSUPPORTED,
                "UNSUPPORTED_CAPABILITY",
                null,
                Message.Status.FAILED);
    }

    public enum Disposition {
        ACCEPTED,
        REJECTED,
        UNKNOWN,
        UNSUPPORTED
    }
}
