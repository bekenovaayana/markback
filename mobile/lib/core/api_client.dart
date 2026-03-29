import "package:dio/dio.dart";
import "package:flutter_riverpod/flutter_riverpod.dart";

/// Base URL: `--dart-define=API_BASE_URL=http://10.0.2.2:8000` (Android emulator → host).
const _kDefaultBaseUrl = "http://10.0.2.2:8000";

final apiBaseUrlProvider = Provider<String>((ref) {
  const fromEnv = String.fromEnvironment("API_BASE_URL", defaultValue: "");
  final url = fromEnv.isNotEmpty ? fromEnv : _kDefaultBaseUrl;
  return url.endsWith("/") ? url.substring(0, url.length - 1) : url;
});

/// Optional Bearer token: `--dart-define=API_TOKEN=...` or override in app.
final apiAccessTokenProvider = Provider<String?>((ref) {
  const t = String.fromEnvironment("API_TOKEN", defaultValue: "");
  return t.isEmpty ? null : t;
});

final dioProvider = Provider<Dio>((ref) {
  final base = ref.watch(apiBaseUrlProvider);
  // ignore: avoid_print
  print("BASE URL: $base");
  final token = ref.watch(apiAccessTokenProvider);

  final dio = Dio(
    BaseOptions(
      baseUrl: base,
      connectTimeout: const Duration(seconds: 15),
      receiveTimeout: const Duration(seconds: 15),
      headers: <String, dynamic>{
        if (token != null && token.isNotEmpty) "Authorization": "Bearer $token",
      },
    ),
  );

  return dio;
});
