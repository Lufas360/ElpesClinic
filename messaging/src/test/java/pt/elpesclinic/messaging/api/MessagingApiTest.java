package pt.elpesclinic.messaging.api;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;

import java.util.Arrays;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.MessagingChannel;

class MessagingApiTest {
    private static final int MAX_BODY_BYTES = 128;

    @Test
    void healthResponseIsSafeWhenProviderConfigurationIsAbsent() {
        var internalDiagnostic =
                "credential missing for asset-fictional at C:\\runtime\\messaging\\provider.json";
        var api = api(
                ApiEnvironment.DEVELOPMENT,
                HealthReport.degraded(
                        HealthCode.PROVIDER_CONFIGURATION_MISSING, internalDiagnostic),
                List.of());

        var response = api.handle(ApiRequest.get("/health"));

        assertEquals(200, response.statusCode());
        var health = assertInstanceOf(HealthResponse.class, response.body());
        assertEquals(HealthState.DEGRADED, health.state());
        assertEquals(HealthCode.PROVIDER_CONFIGURATION_MISSING, health.code());
        assertEquals(
                Set.of("state", "code"),
                Arrays.stream(HealthResponse.class.getRecordComponents())
                        .map(component -> component.getName())
                        .collect(Collectors.toSet()));
        assertFalse(response.toString().contains(internalDiagnostic));
        assertFalse(response.toString().contains("asset-fictional"));
        assertFalse(response.toString().contains("provider.json"));
    }

    @Test
    void connectionStatusUsesOnlyNormalizedStateAndCapabilities() {
        var connection = new ChannelConnection(
                "connection-fictional",
                "meta",
                MessagingChannel.WHATSAPP,
                Set.of(MessagingCapability.TEXT, MessagingCapability.DELIVERY_RECEIPTS));
        var api = api(
                ApiEnvironment.DEVELOPMENT,
                HealthReport.healthy(),
                List.of(new ConnectionReport(connection, ConnectionState.CONNECTED)));

        var response = api.handle(ApiRequest.get("/api/v1/provider/status"));

        assertEquals(200, response.statusCode());
        var status = assertInstanceOf(ConnectionStatusResponse.class, response.body());
        assertEquals(1, status.connections().size());
        assertEquals(
                new ConnectionStatusResponse.Connection(
                        "connection-fictional",
                        MessagingChannel.WHATSAPP,
                        ConnectionState.CONNECTED,
                        Set.of(
                                MessagingCapability.TEXT,
                                MessagingCapability.DELIVERY_RECEIPTS)),
                status.connections().getFirst());
        assertEquals(
                Set.of("connectionId", "channel", "state", "capabilities"),
                Arrays.stream(ConnectionStatusResponse.Connection.class.getRecordComponents())
                        .map(component -> component.getName())
                        .collect(Collectors.toSet()));
    }

    @Test
    void invalidMutationsReturnStableErrorsBeforeAnyMutation() {
        var mutations = new AtomicInteger();
        var api = api(ApiEnvironment.DEVELOPMENT, mutations);
        var path = "/api/v1/conversations/conversation-fictional/messages";

        assertError(
                api.handle(ApiRequest.post(path, "text/plain", "Fictional text")),
                400,
                "INVALID_CONTENT_TYPE");
        assertError(
                api.handle(ApiRequest.post(
                        path,
                        "application/json",
                        "{\"text\":\"Fictional hello\",\"provider\":\"client-selected\"}")),
                400,
                "UNKNOWN_FIELD");
        assertError(
                api.handle(ApiRequest.post(
                        path,
                        "application/json",
                        "{\"text\":\"" + "x".repeat(MAX_BODY_BYTES) + "\"}")),
                413,
                "BODY_TOO_LARGE");
        assertError(
                api.handle(ApiRequest.post(
                        "/api/v1/conversations/conversation%2Fescape/messages",
                        "application/json",
                        "{\"text\":\"Fictional hello\",\"idempotencyKey\":\"request-fictional\"}")),
                400,
                "INVALID_ID");
        for (var invalidBody : List.of(
                "\"text\":null,\"idempotencyKey\":false",
                "[\"text\",\"idempotencyKey\"]",
                "{\"text\":,\"idempotencyKey\":}",
                "{\"text\":\"first\",\"text\":\"second\",\"idempotencyKey\":\"request-fictional\"}",
                "{\"text\":null,\"idempotencyKey\":false}",
                "{\"text\":\"   \",\"idempotencyKey\":\"request-fictional\"}",
                "{\"text\":\"Fictional hello\",\"idempotencyKey\":\"request-fictional\"}{\"extra\":true}",
                "{\"text\":\"Fictional hello\",\"idempotencyKey\":\"request-fictional\"} trailing")) {
            assertError(
                    api.handle(ApiRequest.post(path, "application/json", invalidBody)),
                    400,
                    "INVALID_BODY");
        }

        assertEquals(0, mutations.get());
    }

    @Test
    void simulationRouteIsMountedOnlyInDevelopment() {
        var request = ApiRequest.post(
                "/api/v1/development/simulations/provider-timeout",
                "application/json",
                "{}");

        var development = api(
                ApiEnvironment.DEVELOPMENT,
                ProviderRuntimeKind.MOCK,
                new AtomicInteger(),
                Optional.of(scenario -> ApiResponse.json(202, null)));
        assertEquals(202, development.handle(request).statusCode());

        var developmentWithoutMock = api(
                ApiEnvironment.DEVELOPMENT,
                ProviderRuntimeKind.EXTERNAL,
                new AtomicInteger(),
                Optional.of(scenario -> ApiResponse.json(202, null)));
        assertError(developmentWithoutMock.handle(request), 404, "NOT_FOUND");

        var simulationCalls = new AtomicInteger();
        var invalidSimulation = api(
                ApiEnvironment.DEVELOPMENT,
                ProviderRuntimeKind.MOCK,
                new AtomicInteger(),
                Optional.of(scenario -> {
                    simulationCalls.incrementAndGet();
                    return ApiResponse.json(202, null);
                }));
        assertError(
                invalidSimulation.handle(ApiRequest.post(
                        "/api/v1/development/simulations/provider-timeout",
                        "text/plain",
                        "x".repeat(MAX_BODY_BYTES + 1))),
                400,
                "INVALID_CONTENT_TYPE");
        assertError(
                invalidSimulation.handle(ApiRequest.post(
                        "/api/v1/development/simulations/provider-timeout",
                        "application/json",
                        "x".repeat(MAX_BODY_BYTES + 1))),
                413,
                "BODY_TOO_LARGE");
        assertError(
                invalidSimulation.handle(ApiRequest.post(
                        "/api/v1/development/simulations/provider-timeout",
                        "application/json",
                        "{\"unexpected\":true}")),
                400,
                "INVALID_BODY");
        assertEquals(0, simulationCalls.get());

        var productionMutations = new AtomicInteger();
        var production = api(
                ApiEnvironment.PRODUCTION,
                ProviderRuntimeKind.MOCK,
                productionMutations,
                Optional.of(scenario -> ApiResponse.json(202, null)));
        assertError(production.handle(request), 404, "NOT_FOUND");
        assertEquals(0, productionMutations.get());
    }

    @Test
    void validJsonWithUtf8CharsetMutatesExactlyOnceAndPropagatesItsOutcome() {
        var mutations = new AtomicInteger();
        var api = new MessagingApi(
                ApiEnvironment.DEVELOPMENT,
                HealthReport::healthy,
                List::of,
                mutation -> {
                    mutations.incrementAndGet();
                    assertEquals("conversation-fictional", mutation.conversationId());
                    assertEquals("Fictional hello", mutation.text());
                    assertEquals("request-fictional", mutation.idempotencyKey());
                    return ApiResponse.json(409, new ApiError("IDEMPOTENCY_CONFLICT"));
                },
                ProviderRuntimeKind.EXTERNAL,
                Optional.empty(),
                MAX_BODY_BYTES);

        var response = api.handle(ApiRequest.post(
                "/api/v1/conversations/conversation-fictional/messages",
                "Application/JSON; charset=UTF-8",
                "{\"text\":\"Fictional hello\",\"idempotencyKey\":\"request-fictional\"}"));

        assertError(response, 409, "IDEMPOTENCY_CONFLICT");
        assertEquals(1, mutations.get());
    }

    private static MessagingApi api(
            ApiEnvironment environment,
            HealthReport health,
            List<ConnectionReport> connections) {
        return new MessagingApi(
                environment,
                () -> health,
                () -> connections,
                mutation -> ApiResponse.json(202, null),
                ProviderRuntimeKind.EXTERNAL,
                Optional.empty(),
                MAX_BODY_BYTES);
    }

    private static MessagingApi api(ApiEnvironment environment, AtomicInteger mutations) {
        return api(environment, mutations, Optional.empty());
    }

    private static MessagingApi api(
            ApiEnvironment environment,
            AtomicInteger mutations,
            Optional<java.util.function.Function<String, ApiResponse>> simulator) {
        return api(environment, ProviderRuntimeKind.EXTERNAL, mutations, simulator);
    }

    private static MessagingApi api(
            ApiEnvironment environment,
            ProviderRuntimeKind providerRuntime,
            AtomicInteger mutations,
            Optional<java.util.function.Function<String, ApiResponse>> simulator) {
        return new MessagingApi(
                environment,
                HealthReport::healthy,
                List::of,
                mutation -> {
                    mutations.incrementAndGet();
                    return ApiResponse.json(202, null);
                },
                providerRuntime,
                simulator,
                MAX_BODY_BYTES);
    }

    private static void assertError(ApiResponse response, int statusCode, String code) {
        assertEquals(statusCode, response.statusCode());
        var error = assertInstanceOf(ApiError.class, response.body());
        assertEquals(code, error.code());
        assertFalse(error.toString().contains("Fictional hello"));
        assertFalse(error.toString().contains("client-selected"));
    }
}
