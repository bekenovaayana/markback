import "package:flutter/material.dart";
import "package:flutter_riverpod/flutter_riverpod.dart";

import "features/wallet/presentation/wallet_screen.dart";

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ProviderScope(child: MarketplaceApp()));
}

class MarketplaceApp extends StatelessWidget {
  const MarketplaceApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: "Marketplace",
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
        useMaterial3: true,
      ),
      home: const WalletScreen(),
    );
  }
}
