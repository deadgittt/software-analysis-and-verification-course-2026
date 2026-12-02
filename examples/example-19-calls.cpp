int absolute_value(int x) {
    return x < 0 ? -x : x;
}

int check_calls(int n) {
    int x = 5;

    if (x > 7) {
        //int x = 2;
        x = absolute_value(x - 1);
    }

    return x;
}
