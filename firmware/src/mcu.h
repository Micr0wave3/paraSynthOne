// The registers of the STM32F072 that this firmware uses, from the reference manual RM0091.
#pragma once
#include <stdint.h>
#define REG(a) (*(volatile uint32_t *)(a))
#define REG16(a) (*(volatile uint16_t *)(a))
#define REG8(a) (*(volatile uint8_t *)(a))

#define RCC_CR REG(0x40021000)
#define RCC_CFGR REG(0x40021004)
#define RCC_AHBENR REG(0x40021014)
#define RCC_APB2ENR REG(0x40021018)
#define RCC_APB1ENR REG(0x4002101c)
#define RCC_APB1RSTR REG(0x40021010)
#define RCC_CFGR3 REG(0x40021030)
#define RCC_CR2 REG(0x40021034)
#define FLASH_ACR REG(0x40022000)
#define FLASH_KEYR REG(0x40022004)
#define FLASH_SR REG(0x4002200c)
#define FLASH_CR REG(0x40022010)
#define FLASH_AR REG(0x40022014)
#define CRS_CR REG(0x40006c00)
#define SYSCFG_CFGR1 REG(0x40010000)
#define SYST_CSR REG(0xe000e010)
#define SYST_RVR REG(0xe000e014)
#define SYST_CVR REG(0xe000e018)
#define SCB_AIRCR REG(0xe000ed0c)

#define GPIOA 0x48000000
#define GPIOB 0x48000400
#define MODER(p) REG((p)+0)
#define OTYPER(p) REG((p)+4)
#define OSPEEDR(p) REG((p)+8)
#define PUPDR(p) REG((p)+12)
#define IDR(p) REG((p)+16)
#define BSRR(p) REG((p)+24)
#define AFR(p, hi) REG((p)+32+4*(hi))

#define SPI1 0x40013000
#define SPI2 0x40003800
#define SPI_CR1(s) REG(s)
#define SPI_CR2(s) REG((s)+4)
#define SPI_SR(s) REG((s)+8)
#define SPI_DR(s) REG16((s)+12)

#define TIM2 0x40000000
#define TIM3 0x40000400
#define TIM_CR1(t) REG(t)
#define TIM_SMCR(t) REG((t)+8)
#define TIM_SR(t) REG((t)+16)
#define TIM_EGR(t) REG((t)+20)
#define TIM_CCMR1(t) REG((t)+24)
#define TIM_CCER(t) REG((t)+32)
#define TIM_CNT(t) REG((t)+36)
#define TIM_PSC(t) REG((t)+40)
#define TIM_ARR(t) REG((t)+44)
#define TIM_CCR1(t) REG((t)+52)

#define ADC_ISR REG(0x40012400)
#define ADC_CR REG(0x40012408)
#define ADC_CFGR1 REG(0x4001240c)
#define ADC_CFGR2 REG(0x40012410)
#define ADC_SMPR REG(0x40012414)
#define ADC_CHSELR REG(0x40012428)
#define ADC_CCR REG(0x40012708)
#define VREFINT_CAL REG16(0x1ffff7ba)

#define DMA_CCR(ch) REG(0x40020008+20*((ch)-1))
#define DMA_CNDTR(ch) REG(0x4002000c+20*((ch)-1))
#define DMA_CPAR(ch) REG(0x40020010+20*((ch)-1))
#define DMA_CMAR(ch) REG(0x40020014+20*((ch)-1))

#define USART1_CR1 REG(0x40013800)
#define USART1_CR3 REG(0x40013808)
#define USART1_BRR REG(0x4001380c)
#define USART1_ISR REG(0x4001381c)
#define USART1_ICR REG(0x40013820)
#define USART1_RDR 0x40013824
#define USART1_TDR REG(0x40013828)

#define I2C1_CR1 REG(0x40005400)
#define I2C1_CR2 REG(0x40005404)
#define I2C1_TIMINGR REG(0x40005410)
#define I2C1_ISR REG(0x40005418)
#define I2C1_ICR REG(0x4000541c)
#define I2C1_TXDR REG(0x40005428)

#define USB_EPR(n) REG(0x40005c00+4*(n))
#define USB_CNTR REG(0x40005c40)
#define USB_ISTR REG(0x40005c44)
#define USB_DADDR REG(0x40005c4c)
#define USB_BTABLE REG(0x40005c50)
#define USB_BCDR REG(0x40005c58)
#define PMA(at) REG16(0x40006000+(at))
