int check_ariphmetic() {
    int x = 0;
    x = x + 1;          // BinaryOperator
    x = x - 1;
    x += 1;             // CompoundAssignOperator
    x -= 1;
    x++;                // UnaryOperator
    x--;
    ++x;
    --x;

    if (x == 0) {
        x = 2;
        x *= 2;
    } else if (x == 1) {
        return 666;
    } else return 777;
    x = 1;              // BinaryOperator
    x = x * 1;
    x *= 1;             // CompoundAssignOperator
    x = x / 1;
    x /= 1;

    return x;
}