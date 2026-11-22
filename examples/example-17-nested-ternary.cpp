int check_nested_ternary(int x, int y) {
    int result = x > 0 ? (y > 0 ? 1 : 2) : (y < 0 ? 3 : 4);
    return result > 2 ? result : -result;
}
