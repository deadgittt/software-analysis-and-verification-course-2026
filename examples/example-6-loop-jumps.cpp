int check_loop_jumps(int n) {
    int x = 0;
    while (x < n) {
        x++;
        if (x == 2) {
            continue;
        }
        if (x == 5) {
            break;
        }
    }
    return x;
}
