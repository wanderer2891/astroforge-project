/* Time base, fault switch and wire trace. */
#include <stdio.h>
#include "FreeRTOS.h"
#include "task.h"
#include "SMM_MPS2.h"
#include "sim_internal.h"

#define SIM_TRACE_LEN    64

typedef struct
{
    uint8_t ucKind;
    uint8_t ucA;
    uint8_t ucB;
} SimTraceEntry_t;

volatile SimFault_t eSimFault = SIM_FAULT_NONE;

static SimTraceEntry_t xTrace[ SIM_TRACE_LEN ];
static uint32_t ulTraceCount = 0;

/* TIMER1 counts down from 0xFFFFFFFF for ever. */
uint32_t SIM_Ticks( void )
{
    return 0xFFFFFFFFu - CMSDK_TIMER1->VALUE;
}

uint32_t SIM_Micros( void )
{
    return SIM_Ticks() / SIM_TICKS_PER_US;
}

uint32_t SIM_ElapsedUs( uint32_t ulStart )
{
    /* SIM_Micros() wraps at 2^32 / 25, not at 2^32, so go back to ticks. */
    return ( SIM_Ticks() - ( ulStart * SIM_TICKS_PER_US ) ) / SIM_TICKS_PER_US;
}

void SIM_SetFault( SimFault_t eFault )
{
    eSimFault = eFault;
}

void SIM_Trace( SimTraceKind_t eKind, uint8_t ucA, uint8_t ucB )
{
    if( ulTraceCount < SIM_TRACE_LEN )
    {
        xTrace[ ulTraceCount ] = ( SimTraceEntry_t ) { ( uint8_t ) eKind, ucA, ucB };
    }

    ulTraceCount++;
}

void SIM_TraceClear( void )
{
    ulTraceCount = 0;
}

void SIM_TracePrint( void )
{
    uint32_t ulShown = ( ulTraceCount < SIM_TRACE_LEN ) ? ulTraceCount : SIM_TRACE_LEN;

    printf( "   wire: " );

    for( uint32_t i = 0; i < ulShown; i++ )
    {
        const SimTraceEntry_t * px = &xTrace[ i ];

        if( i > 0 )
        {
            printf( " | " );
        }

        switch( px->ucKind )
        {
            case SIM_TRACE_START:   printf( "S" ); break;
            case SIM_TRACE_RESTART: printf( "Sr" ); break;
            case SIM_TRACE_STOP:    printf( "P" ); break;
            case SIM_TRACE_ADDR:    printf( "0x%02x+%c", px->ucA >> 1, ( px->ucA & 1u ) ? 'R' : 'W' ); break;
            case SIM_TRACE_TX:      printf( "0x%02x", px->ucA ); break;
            case SIM_TRACE_RX:      printf( "[0x%02x]", px->ucA ); break;
            case SIM_TRACE_ACK:     printf( "A" ); break;
            case SIM_TRACE_NACK:    printf( "N" ); break;
            case SIM_TRACE_STUCK:   printf( "SDA stuck low" ); break;
            case SIM_TRACE_CLOCK:   printf( "clk" ); break;
            case SIM_TRACE_CS_LOW:  printf( "CS low" ); break;
            case SIM_TRACE_CS_HIGH: printf( "CS high" ); break;
            case SIM_TRACE_SPI:     printf( "0x%02x>[0x%02x]", px->ucA, px->ucB ); break;
            default:            break;
        }
    }

    if( ulTraceCount > SIM_TRACE_LEN )
    {
        printf( " | ... %u more", ( unsigned ) ( ulTraceCount - SIM_TRACE_LEN ) );
    }

    printf( "\r\n" );
}
