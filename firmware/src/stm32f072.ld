/* STM32F072CB: 128 KB of flash, the last 32 KB of it for patterns and settings; 16 KB of RAM */
MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 96K   RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 16K }
ENTRY(Reset_Handler)
_estack = ORIGIN(RAM)+LENGTH(RAM);
SECTIONS {
  .text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .ARM.exidx : { *(.ARM.exidx*) } > FLASH
  .data : { . = ALIGN(4); _sdata = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT > FLASH
  _sidata = LOADADDR(.data);
  .bss (NOLOAD) : { . = ALIGN(4); _sbss = .; *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; } > RAM
  .noinit (NOLOAD) : { *(.noinit*) } > RAM
  _end = .; end = .;
  ASSERT(_estack-_end >= 3K, "less than 3 KB left for the stack")
}
