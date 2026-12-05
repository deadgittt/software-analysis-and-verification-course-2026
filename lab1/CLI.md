```sh
python3 main.py --help
python3 main.py examples/example-1.cpp main --view
python3 main.py examples/example-1.cpp main --output output/main.png
python3 main.py examples/example-1.cpp main --output output/main.dot
python3 main.py examples/example-2-if.cpp check_if --output output/check_if.svg --view
python3 main.py examples/example-fib.cpp fib --output output/fib.svg --view
python3 main.py examples/example-fib.cpp fib --output output/fib-raw.svg --no-merge --view
python3 main.py examples/example-1.cpp main --model asg --view
python3 main.py examples/example-fib.cpp fib --model asg --output output/asg-fib.svg --view
python3 main.py examples/example-21-asg-refers-to.cpp check_asg_refers_to --model asg --asg-edge refers_to --output output/asg-refers-to.png --view
python3 main.py examples/example-22-asg-calls.cpp check_asg_calls --model asg --asg-edge calls --output output/asg-calls.png --view
python3 main.py examples/example-23-asg-goto-target.cpp check_asg_goto_target --model asg --asg-edge goto_target --output output/asg-goto-target.png --view
python3 main.py examples/example-24-asg-has-type.cpp check_asg_has_type --model asg --asg-edge has_type --output output/asg-has-type.png --view
python3 main.py examples/example-25-asg-return-target.cpp check_asg_return_target --model asg --asg-edge return_target --output output/asg-return-target.png --view
python3 main.py examples/example-26-asg-reads.cpp check_asg_reads --model asg --asg-edge reads --output output/asg-reads.png --view
python3 main.py examples/example-27-asg-writes.cpp check_asg_writes --model asg --asg-edge writes --output output/asg-writes.png --view
python3 main.py examples/example-28-asg-takes-address-of.cpp check_asg_takes_address_of --model asg --asg-edge takes_address_of --output output/asg-takes-address-of.png --view
python3 main.py examples/example-29-asg-aliases.cpp check_asg_aliases --model asg --asg-edge aliases --output output/asg-aliases.png --view
```
