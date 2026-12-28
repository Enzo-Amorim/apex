# SPDX-License-Identifier: MIT
# The painter for the driver display, on a PC. The program for the unit is built by ../Makefile, which takes every *.c of this folder.
#   make pc     build/libdash.so, with the sanitizer for undefined behaviour
#   make test   the tests; PARTS="track pages" runs only these
#   make arm    compiles the same files as for the unit: no warning, small frames, and no call that the unit does not have
#   make sheet  build/track-sheet.jpg
#   make font   font_sport.c again from the fonts in FONTS
SRC   := canvas.c dash.c demo.c font_data.c font_sport.c lap.c quick.c sport.c track.c
HEAD  := canvas.h dash.h lap.h look.h quick.h sport.h track.h
WARN  := -std=c11 -Wall -Wextra -Wconversion -Wno-sign-conversion -Werror
PY    ?= python3
FONTS ?= ../../refs/fonts

pc: build/libdash.so build/libdash-whole.so
# the same, painting every picture from nothing: what painting only what changed is compared with
build/libdash-whole.so: $(SRC) $(HEAD) pc/shim.c
	@mkdir -p build
	$(CC) $(WARN) $(PC_EXTRA) -DSPORT_WHOLE -O2 -g -fPIC -shared -fsanitize=undefined -fno-sanitize-recover=undefined -o $@ $(SRC) pc/shim.c
build/libdash.so: $(SRC) $(HEAD) pc/shim.c
	@mkdir -p build
	$(CC) $(WARN) $(PC_EXTRA) -O2 -g -fPIC -shared -fsanitize=undefined -fno-sanitize-recover=undefined -o $@ $(SRC) pc/shim.c
test: pc
	$(PY) tests/test_core.py $(PARTS)
# the flags are those of ../vendor/openihu-sdk/sdk.mk and ../Makefile
ARM := --target=thumbv7-pc-windows-msvc -mcpu=cortex-a15 -mthumb -mfpu=vfpv4-d16 -mno-unaligned-access -fno-vectorize -fno-slp-vectorize -mno-movt -O2 -ffreestanding \
       -fno-builtin -fno-stack-protector -mno-stack-arg-probe -fshort-wchar -std=c11 -Wall -Wextra -Wdouble-promotion -Wframe-larger-than=3900 -Werror
arm:
	@mkdir -p build/arm
	@for f in $(SRC); do clang $(ARM) -c $$f -o build/arm/$$f.o || exit 1; done
	@$(PY) tools/calls.py build/arm
sheet: pc
	$(PY) tools/sheet.py
font:
	$(PY) tools/make-font.py sport $(FONTS)
clean:
	rm -rf build
.PHONY: pc test arm sheet font clean
