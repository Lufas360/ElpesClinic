package pt.elpesclinic.messaging.api;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.StreamReadFeature;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.json.JsonMapper;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.function.Function;
import java.util.function.Supplier;
import java.util.regex.Pattern;

public final class MessagingApi {
    private static final String STATUS_PATH = "/api/v1/provider/status";
    private static final String DEVELOPMENT_PREFIX = "/api/v1/development/simulations/";
    private static final Pattern SEND_PATH =
            Pattern.compile("^/api/v1/conversations/([^/]+)/messages$");
    private static final Pattern SAFE_ID = Pattern.compile("^[A-Za-z0-9_-]+$");
    private static final Set<String> SEND_FIELDS = Set.of("text", "idempotencyKey");
    private static final Set<String> SIMULATIONS = Set.of(
            "provider-timeout", "provider-rejection", "inbound-text", "delivery");
    private static final JsonMapper JSON = JsonMapper.builder()
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .build();
    private static final String OPEN_API = loadOpenApi();

    private final ApiEnvironment environment;
    private final Supplier<HealthReport> health;
    private final Supplier<List<ConnectionReport>> connections;
    private final Function<SendMutation, ApiResponse> mutationHandler;
    private final ProviderRuntimeKind providerRuntime;
    private final Optional<Function<String, ApiResponse>> simulator;
    private final int maxBodyBytes;

    public MessagingApi(
            ApiEnvironment environment,
            Supplier<HealthReport> health,
            Supplier<List<ConnectionReport>> connections,
            Function<SendMutation, ApiResponse> mutationHandler,
            ProviderRuntimeKind providerRuntime,
            Optional<Function<String, ApiResponse>> simulator,
            int maxBodyBytes) {
        this.environment = Objects.requireNonNull(environment, "environment must not be null");
        this.health = Objects.requireNonNull(health, "health must not be null");
        this.connections = Objects.requireNonNull(connections, "connections must not be null");
        this.mutationHandler =
                Objects.requireNonNull(mutationHandler, "mutationHandler must not be null");
        this.providerRuntime =
                Objects.requireNonNull(providerRuntime, "providerRuntime must not be null");
        this.simulator = Objects.requireNonNull(simulator, "simulator must not be null");
        if (maxBodyBytes < 1) {
            throw new IllegalArgumentException("maxBodyBytes must be positive");
        }
        this.maxBodyBytes = maxBodyBytes;
    }

    public ApiResponse handle(ApiRequest request) {
        Objects.requireNonNull(request, "request must not be null");
        if (request.method().equals("GET") && request.path().equals("/health")) {
            var report = Objects.requireNonNull(health.get(), "health report must not be null");
            return ApiResponse.json(200, new HealthResponse(report.state(), report.code()));
        }
        if (request.method().equals("GET") && request.path().equals("/openapi.json")) {
            return ApiResponse.json(200, OPEN_API);
        }
        if (request.method().equals("GET") && request.path().equals(STATUS_PATH)) {
            var safeConnections = Objects.requireNonNull(
                            connections.get(), "connection reports must not be null")
                    .stream()
                    .map(report -> new ConnectionStatusResponse.Connection(
                            report.connection().id(),
                            report.connection().channel(),
                            report.state(),
                            report.connection().capabilities()))
                    .toList();
            return ApiResponse.json(200, new ConnectionStatusResponse(safeConnections));
        }
        if (request.method().equals("POST") && request.path().startsWith(DEVELOPMENT_PREFIX)) {
            return handleSimulation(request);
        }
        if (request.method().equals("POST")) {
            var match = SEND_PATH.matcher(request.path());
            if (match.matches()) {
                return handleSend(request, match.group(1));
            }
        }
        return error(404, "NOT_FOUND");
    }

    private ApiResponse handleSimulation(ApiRequest request) {
        if (environment != ApiEnvironment.DEVELOPMENT
                || providerRuntime != ProviderRuntimeKind.MOCK
                || simulator.isEmpty()) {
            return error(404, "NOT_FOUND");
        }
        if (!isJsonContentType(request.contentType())) {
            return error(400, "INVALID_CONTENT_TYPE");
        }
        if (request.body() == null) {
            return error(400, "INVALID_BODY");
        }
        if (request.body().getBytes(StandardCharsets.UTF_8).length > maxBodyBytes) {
            return error(413, "BODY_TOO_LARGE");
        }
        var document = parseCompleteJson(request.body());
        if (document.isEmpty() || !document.orElseThrow().isObject()
                || !document.orElseThrow().isEmpty()) {
            return error(400, "INVALID_BODY");
        }
        var scenario = request.path().substring(DEVELOPMENT_PREFIX.length());
        if (!SIMULATIONS.contains(scenario)) {
            return error(400, "INVALID_SIMULATION");
        }
        return Objects.requireNonNull(
                simulator.orElseThrow().apply(scenario), "simulation result must not be null");
    }

    private ApiResponse handleSend(ApiRequest request, String conversationId) {
        if (!isJsonContentType(request.contentType())) {
            return error(400, "INVALID_CONTENT_TYPE");
        }
        var body = request.body();
        if (body == null) {
            return error(400, "INVALID_BODY");
        }
        if (body.getBytes(StandardCharsets.UTF_8).length > maxBodyBytes) {
            return error(413, "BODY_TOO_LARGE");
        }
        if (!SAFE_ID.matcher(conversationId).matches()) {
            return error(400, "INVALID_ID");
        }

        var parsed = parseCompleteJson(body);
        if (parsed.isEmpty()) {
            return error(400, "INVALID_BODY");
        }
        var document = parsed.orElseThrow();
        if (document == null || !document.isObject()) {
            return error(400, "INVALID_BODY");
        }
        var fields = document.propertyStream()
                .map(java.util.Map.Entry::getKey)
                .collect(java.util.stream.Collectors.toSet());
        if (!SEND_FIELDS.containsAll(fields)) {
            return error(400, "UNKNOWN_FIELD");
        }
        if (!fields.containsAll(SEND_FIELDS)
                || !validText(document.get("text"))
                || !validText(document.get("idempotencyKey"))) {
            return error(400, "INVALID_BODY");
        }

        var mutation = new SendMutation(
                conversationId,
                document.get("text").textValue(),
                document.get("idempotencyKey").textValue());
        return Objects.requireNonNull(
                mutationHandler.apply(mutation), "mutation result must not be null");
    }

    private static boolean validText(JsonNode value) {
        return value != null && value.isTextual() && !value.textValue().isBlank();
    }

    private static Optional<JsonNode> parseCompleteJson(String body) {
        try {
            return Optional.ofNullable(JSON.readTree(body));
        } catch (JsonProcessingException error) {
            return Optional.empty();
        }
    }

    private static boolean isJsonContentType(String contentType) {
        if (contentType == null) {
            return false;
        }
        var parts = contentType.split(";", -1);
        if (!parts[0].trim().equalsIgnoreCase("application/json")) {
            return false;
        }
        for (int index = 1; index < parts.length; index++) {
            var parameter = parts[index].trim().split("=", 2);
            if (parameter.length != 2
                    || !parameter[0].trim().equalsIgnoreCase("charset")
                    || !stripQuotes(parameter[1].trim())
                            .toLowerCase(Locale.ROOT)
                            .equals("utf-8")) {
                return false;
            }
        }
        return true;
    }

    private static String stripQuotes(String value) {
        if (value.length() >= 2 && value.startsWith("\"") && value.endsWith("\"")) {
            return value.substring(1, value.length() - 1);
        }
        return value;
    }

    private static String loadOpenApi() {
        try (var input = MessagingApi.class.getResourceAsStream("/openapi.json")) {
            if (input == null) {
                throw new IllegalStateException("OpenAPI contract is missing");
            }
            return new String(input.readAllBytes(), StandardCharsets.UTF_8);
        } catch (IOException error) {
            throw new IllegalStateException("OpenAPI contract could not be loaded", error);
        }
    }

    private static ApiResponse error(int statusCode, String code) {
        return ApiResponse.json(statusCode, new ApiError(code));
    }
}
