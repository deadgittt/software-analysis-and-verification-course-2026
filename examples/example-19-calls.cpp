int absolute_value(int x) {
    return x < 0 ? -x : x;
}

int check_calls(int n) {
    int x = absolute_value(n);
    if (absolute_value(x) > 3) {
        absolute_value(x);
        x = absolute_value(x - 1);
    }
    return absolute_value(x);
}
