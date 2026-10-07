package pt.elpesclinic.messaging.api;

import java.util.Objects;

public record HealthReport(HealthState state, HealthCode code, String internalDiagnostic) {
    public HealthReport {
        state = Objects.requireNonNull(state, "state must not be null");
        code = Objects.requireNonNull(code, "code must not be null");
        if (state == HealthState.HEALTHY && code != HealthCode.OK) {
            throw new IllegalArgumentException("A healthy report must use the OK code");
        }
        if (state == HealthState.DEGRADED && code == HealthCode.OK) {
            throw new IllegalArgumentException("A degraded report cannot use the OK code");
        }
    }

    public static HealthReport healthy() {
        return new HealthReport(HealthState.HEALTHY, HealthCode.OK, null);
    }

    public static HealthReport degraded(HealthCode code, String internalDiagnostic) {
        return new HealthReport(HealthState.DEGRADED, code, internalDiagnostic);
    }
}
