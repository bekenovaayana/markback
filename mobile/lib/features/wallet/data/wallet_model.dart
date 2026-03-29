class Wallet {
  final double balance;
  final String currency;

  const Wallet({
    required this.balance,
    this.currency = "KGS",
  });

  factory Wallet.fallback() => const Wallet(balance: 0, currency: "KGS");

  factory Wallet.fromJson(Map<String, dynamic> json) {
    final raw = json["balance"];
    double balance = 0;
    if (raw is num) {
      balance = raw.toDouble();
    }
    final cur = (json["currency"] as String?)?.trim();
    return Wallet(
      balance: balance,
      currency: (cur != null && cur.isNotEmpty) ? cur : "KGS",
    );
  }
}
