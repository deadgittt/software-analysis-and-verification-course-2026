int check_goto(int n) {
    int x = 0;
    
start:
    x++;

    if (x == 2) {
        goto condition;
    }

    if (x == 5) {
        goto end;
    }

condition:
    if (x < n) {
        goto start;
    }

end:
    return x;
}