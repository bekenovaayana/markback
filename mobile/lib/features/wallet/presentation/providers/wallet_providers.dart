import "package:flutter_riverpod/flutter_riverpod.dart";

import "../../../../core/api_client.dart";
import "../../data/wallet_model.dart";
import "../../data/wallet_repository.dart";

final walletRepositoryProvider = Provider<WalletRepository>((ref) {
  return WalletRepository(ref.watch(dioProvider));
});

/// Always completes with a [Wallet] — backend error/404 → fallback balance 0.
final walletProvider = FutureProvider<Wallet>((ref) async {
  final repo = ref.watch(walletRepositoryProvider);
  return repo.getWallet();
});
