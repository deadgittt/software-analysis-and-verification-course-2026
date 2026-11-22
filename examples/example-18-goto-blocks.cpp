int check_goto_blocks(int n) {
    int x = 0;
    goto body;
    while (x < n) {
        x++;
    body:
        x += 2;
        x++;
        if (x >= n) goto finish;
    }
    return -1;
finish:
    return x;
}
