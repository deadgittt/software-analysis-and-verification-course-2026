int check_lambda(int x) {
    auto f = [&x](int y) { x = y; return x + y; };
    return f(1);
}