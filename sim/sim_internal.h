/* Shared by the simulator files only. Driver code should not include this. */
#ifndef SIM_INTERNAL_H
#define SIM_INTERNAL_H

#include "sim_bus.h"

#define SIM_TICKS_PER_US    25u     /* the MPS2 timers run at 25 MHz */

extern volatile SimFault_t eSimFault;

uint32_t SIM_Ticks( void );         /* counts up at 25 MHz */

/* The IMU chip as either bus sees it. */
uint8_t  IMU_ReadReg( uint8_t ucReg );
void     IMU_WriteReg( uint8_t ucReg, uint8_t ucValue );

typedef enum
{
    SIM_TRACE_START, SIM_TRACE_RESTART, SIM_TRACE_STOP, SIM_TRACE_ADDR, SIM_TRACE_TX, SIM_TRACE_RX,
    SIM_TRACE_ACK, SIM_TRACE_NACK, SIM_TRACE_STUCK, SIM_TRACE_CLOCK,
    SIM_TRACE_CS_LOW, SIM_TRACE_CS_HIGH, SIM_TRACE_SPI
} SimTraceKind_t;

void     SIM_Trace( SimTraceKind_t eKind, uint8_t ucA, uint8_t ucB );

#endif
