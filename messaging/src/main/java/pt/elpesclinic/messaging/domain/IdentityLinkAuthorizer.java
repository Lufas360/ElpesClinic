package pt.elpesclinic.messaging.domain;

import java.util.Objects;

@FunctionalInterface
public interface IdentityLinkAuthorizer {
    Decision authorize(String sessionId);

    record Decision(Status status, String actorId) {
        public Decision {
            status = Objects.requireNonNull(status, "status must not be null");
            if (status == Status.AUTHORIZED) {
                actorId = DomainValidation.required(actorId, "actorId");
            } else if (actorId != null) {
                throw new IllegalArgumentException(
                        "A denied authorization decision must not expose an actor");
            }
        }

        public static Decision signedOut() {
            return new Decision(Status.SIGNED_OUT, null);
        }

        public static Decision revoked() {
            return new Decision(Status.REVOKED, null);
        }

        public static Decision insufficientPermission() {
            return new Decision(Status.INSUFFICIENT_PERMISSION, null);
        }

        public static Decision authorized(String actorId) {
            return new Decision(Status.AUTHORIZED, actorId);
        }

        boolean isAuthorized() {
            return status == Status.AUTHORIZED;
        }
    }

    enum Status {
        SIGNED_OUT,
        REVOKED,
        INSUFFICIENT_PERMISSION,
        AUTHORIZED
    }
}
