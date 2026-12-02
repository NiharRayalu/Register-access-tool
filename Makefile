all: target_sim
target_sim: target_sim.cpp
	g++ -std=c++17 -Wall -Wextra -O2 -o $@ $<
test: target_sim
	python3 run_tests.py
clean:
	rm -f target_sim
