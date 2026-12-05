void check_empty_bodies(int n) {
    int x = 0;
    while (x++ < n);
    for (int i = 0; i < n; i++) {}
    do {} while (x++ < n);
    return;
}
