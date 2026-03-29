import "package:dio/dio.dart";

import "wallet_model.dart";

/// Loads wallet from API; on any failure returns [Wallet.fallback] (never throws).
class WalletRepository {
  WalletRepository(this._dio);

  final Dio _dio;

  static const _paths = ["/wallet", "/api/wallet"];

  Future<Wallet> getWallet() async {
    for (final path in _paths) {
      try {
        final res = await _dio.get<Map<String, dynamic>>(path);
        final data = res.data;
        if (data != null) {
          return Wallet.fromJson(data);
        }
      } on DioException catch (_) {
        continue;
      } catch (_) {
        continue;
      }
    }
    return Wallet.fallback();
  }
}
