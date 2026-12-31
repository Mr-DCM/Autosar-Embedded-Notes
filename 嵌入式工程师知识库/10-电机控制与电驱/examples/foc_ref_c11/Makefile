CC      := gcc
CFLAGS  := -std=c11 -O2 -Wall -Wextra -Werror -pedantic
LDFLAGS := -lm
SRCS    := iq_math.c svpwm_1r.c flux_obs.c foc_ctrl.c pmsm_sim.c main_test.c
TARGET  := foc_ref_test

.PHONY: all test clean

all: $(TARGET)

$(TARGET): $(SRCS)
	$(CC) $(CFLAGS) $(SRCS) -o $(TARGET) $(LDFLAGS)

test: $(TARGET)
	./$(TARGET)

clean:
	rm -f $(TARGET) $(TARGET).exe
