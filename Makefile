# Builds the two programs for the head unit: build/unit/<name>.exe and its helper apexmotion.exe. Needs GNU make 4.3, clang with lld-link, llvm-ar and llvm-dlltool, python3.
SDK  := vendor/openihu-sdk
B    := build/unit
NAME := $(shell sed -n 's/^ViewProcess *= *\([^ ;]*\)\.exe.*/\1/p' app.conf)
VERSION := $(shell sed -n 's/^VersionName *= *\([^ ;]*\).*/\1/p' app.conf)
TITLE   := $(shell sed -n 's/^ApplicationName *= *\([^;]*[^; ]\).*/\1/p' app.conf)
IHU_SDK := $(SDK)
APP :=
SRCS :=
DASH ?= dash
include $(SDK)/sdk.mk
.DEFAULT_GOAL := unit

BASE  := -I$(B)/gen $(IHU_CFLAGS) -Wextra -Wno-unused-parameter -Wframe-larger-than=3900 -Ivendor/libc -Icore -I$(DASH) -Iapp '-DAPP_VERSION="$(VERSION)"' '-DAPP_NAME="$(TITLE)"'
SOFT  := $(filter-out -W% -mfpu=%,$(IHU_CFLAGS)) -Ih264 -Ih264/libc -Ivendor/libc -Ithird_party/ffmpeg -w -std=c11 -fno-math-errno -ffunction-sections -fdata-sections -DHAVE_AV_CONFIG_H -mfpu=neon
FF    := $(filter-out %_template.c %/neon.S %/asm.S,$(wildcard third_party/ffmpeg/lib*/*.c third_party/ffmpeg/lib*/arm/*.c third_party/ffmpeg/lib*/arm/*.S))
SOFT_OBJS := $(addprefix $(B)/obj/,$(addsuffix .o,$(FF) h264/decoder.c h264/back.S))
OBJS  := $(addprefix $(B)/obj/,$(addsuffix .o,$(wildcard core/*.c $(DASH)/*.c app/*.c app/*.cpp))) $(B)/obj/crt0.o $(B)/obj/ihulib.o $(B)/obj/entry.o
LIBS  := $(B)/lib/libihu_qt.a $(B)/lib/Qt5Core.lib $(B)/lib/Qt5Gui.lib $(B)/lib/Qt5Quick.lib $(B)/lib/libihu_coredll.a $(B)/lib/coredll.lib
EXE   := $(B)/$(NAME).exe
# the helper, a program of its own (motion/helper.c says why): nothing of the core or of Qt in it
HELP  := $(B)/apexmotion.exe
HELP_OBJS := $(B)/obj/motion/helper.c.o $(B)/obj/crt0.o $(B)/obj/ihulib.o $(B)/obj/entry.o
LINK  := lld-link /machine:arm /filealign:0x1000 /subsystem:windows /entry:ihu_arm_entry /nodefaultlib /base:0x10000 /merge:.rdata=.data /opt:ref /Brepro

unit: $(EXE) $(HELP)

$(SOFT_OBJS): $(B)/obj/%.o: %
	@mkdir -p $(@D)
	@clang $(SOFT) -c $< -o $@
$(B)/obj/core/convert.c.o: MORE := -mfpu=neon
$(B)/obj/%.c.o: %.c
	@mkdir -p $(@D)
	@clang $(BASE) -std=c11 $(MORE) -MMD -MP -c $< -o $@
$(B)/obj/motion/%.c.o: motion/%.c Makefile | $(B)/lib/.ce
	@mkdir -p $(@D)
	@clang -I$(B)/gen $(IHU_CFLAGS) -Wextra -Wframe-larger-than=3900 -std=c11 -MMD -MP -c $< -o $@
$(B)/obj/%.cpp.o: %.cpp
	@mkdir -p $(@D)
	@clang++ $(BASE) -std=c++17 -fno-exceptions -fno-rtti -fno-threadsafe-statics -MMD -MP -c $< -o $@
$(B)/obj/crt0.o $(B)/obj/ihulib.o: $(B)/obj/%.o: $(SDK)/crt/%.c
	@mkdir -p $(@D)
	@clang $(IHU_CFLAGS) -c $< -o $@
$(B)/obj/entry.o: $(SDK)/crt/entry.s
	@mkdir -p $(@D)
	@clang --target=thumbv7-pc-windows-msvc -c $< -o $@
$(B)/lib/.qt: app/qt.imports
	@python3 $(SDK)/tools/ihu-cxximports.py $< --lib $(B)/lib --tmp $(B)/imports
	@touch $@
$(B)/lib/.ce: $(SDK)/spec/coredll.spec core/coredll_more.spec
	@mkdir -p $(B)/gen/ihu
	@cp $(SDK)/include/ihu/*.h $(B)/gen/ihu/
	@{ cat $(SDK)/spec/coredll.spec; grep -v '^@dll' core/coredll_more.spec; } > $(B)/gen/coredll.spec
	@python3 $(SDK)/tools/ihu-genimports.py $(B)/gen/coredll.spec --inc $(B)/gen/ihu --lib $(B)/lib --tmp $(B)/imports
	@touch $@

$(OBJS): Makefile app.conf | $(B)/lib/.ce      # the header that comes with the list has to be there first
$(EXE): $(OBJS) $(SOFT_OBJS) $(B)/lib/.qt $(B)/lib/.ce
	@$(LINK) /map:$(@:.exe=.map) /out:$@ $(OBJS) $(SOFT_OBJS) $(LIBS)
	@python3 $(SDK)/tools/ihu-cefix.py $@
	@python3 $(SDK)/tools/ihu-check.py $@
$(HELP): $(HELP_OBJS) $(B)/lib/.ce
	@$(LINK) /map:$(@:.exe=.map) /out:$@ $(HELP_OBJS) $(B)/lib/libihu_coredll.a $(B)/lib/coredll.lib
	@python3 $(SDK)/tools/ihu-cefix.py $@
	@python3 $(SDK)/tools/ihu-check.py $@

pkg: $(EXE) $(HELP)
	@python3 tools/pkg.py

-include $(OBJS:.o=.d) $(HELP_OBJS:.o=.d)
.DELETE_ON_ERROR:
.PHONY: unit pkg
