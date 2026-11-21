int check_while() {
    int x = 0;
    while (x < 15) {
        x++;
        if (x == 5) continue;
        ++x;
        if (x == 15) break;
        x--;
    }
    return x;
}