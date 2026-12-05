int check_logic() {
    int x = 0;
    x = x && 1;     // "BinaryOperator"
    x = x || 1;
    x = !1;         // BinaryOperator = UnaryOperator

    x = x & x;
    x &= x;         // CompoundAssignOperator
    x = x | x;
    x |= x;
    x = x ^ x;
    x ^= x;
    x = ~x;         // UnaryOperator

    int y = 0;
    y = x > 0 && x > 1 ? x : -x;     // BinaryOperator = ConditionalOperator

    if (x = x > 0 ? x && y : x || y) {
        return 1;
    }
    return x < 2026 ? x : -x;
}