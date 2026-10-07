package pt.elpesclinic.messaging.consumer;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.ChannelIdentity;
import pt.elpesclinic.messaging.domain.IdentityLinker;
import pt.elpesclinic.messaging.domain.LinkState;

class IdentityCandidateReviewApiTest {
    private static final Instant NOW = Instant.parse("2026-09-24T10:00:00Z");

    @Test
    void candidateReviewRemainsAvailableOutsideTheDomainPackage() {
        var identity = ChannelIdentity.unlinked(
                "identity-1",
                "meta",
                "instagram",
                "connection-1",
                "participant-1",
                "Example Profile",
                null,
                NOW);

        var reviewed = IdentityLinker.reviewCandidates(
                identity, List.of("contact-1"), identity.version(), NOW.plusSeconds(60));

        assertEquals(LinkState.NEEDS_REVIEW, reviewed.linkState());
    }
}
