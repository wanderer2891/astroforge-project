/* Simulated SPI peripheral with DMA, with the IMU on its chip select. */
#include <string.h>
#include "FreeRTOS.h"
#include "task.h"
#include "SMM_MPS2.h"
#include "sim_internal.h"

#define BYTE_TICKS       20u                /* 8 bits at 10 MHz = 0.8 us */
#define VECTOR_COUNT     48u                /* 16 system + 32 external on a Cortex-M3 here */
#define DMA_MAX_LEN      64u

static uint32_t ulVectors[ VECTOR_COUNT ] __attribute__( ( aligned( 256 ) ) );

static uint32_t ulMode = 0;
static bool bSelected = false;
static bool bHaveCommand = false;           /* first byte after CS low = register */
static bool bReading = false;
static uint8_t ucReg = 0;
static uint8_t ucRx = 0xFF;
static uint8_t ucLastBit = 0;
static uint32_t ulStartTicks = 0;
static uint32_t ulNeedTicks = 0;

static volatile bool bDmaBusy = false;
static uint8_t * pucDmaRx = NULL;
static size_t xDmaLen = 0;
static uint8_t ucDmaShadow[ DMA_MAX_LEN ];  /* what the wires delivered */

__attribute__( ( weak ) ) void SPI_DMA_IRQHandler( void )
{
}

/* TIMER0 stands in for the DMA engine: it fires when the last bit is over. */
static void prvDmaDone( void )
{
    CMSDK_TIMER0->CTRL = 0;
    CMSDK_TIMER0->INTCLEAR = 1;

    memcpy( pucDmaRx, ucDmaShadow, xDmaLen );
    bDmaBusy = false;

    SPI_DMA_IRQHandler();
}

void SIM_Init( void )
{
    /* TIMER1: free-running time base. */
    CMSDK_TIMER1->CTRL = 0;
    CMSDK_TIMER1->RELOAD = 0xFFFFFFFFu;
    CMSDK_TIMER1->VALUE = 0xFFFFFFFFu;
    CMSDK_TIMER1->CTRL = CMSDK_TIMER_CTRL_EN_Msk;

    /* The demo's own vector table points TIMER0 at a FreeRTOS test. Copy the
     * table to RAM, change that one entry, and tell the CPU to use the copy. */
    const uint32_t * pulOld = ( const uint32_t * ) SCB->VTOR;

    for( uint32_t i = 0; i < VECTOR_COUNT; i++ )
    {
        ulVectors[ i ] = pulOld[ i ];
    }

    ulVectors[ 16 + TIMER0_IRQn ] = ( uint32_t ) prvDmaDone;
    SCB->VTOR = ( uint32_t ) ulVectors;
    __DSB();

    /* A handler that calls FreeRTOS "FromISR" functions must not be more
     * urgent than configMAX_SYSCALL_INTERRUPT_PRIORITY (4). Bigger = less urgent. */
    NVIC->IP[ TIMER0_IRQn ] = 0x80;
    NVIC_EnableIRQ( TIMER0_IRQn );
}

void SPI_SetMode( uint32_t ulNewMode )
{
    ulMode = ulNewMode & 3u;
}

void SPI_Select( void )
{
    bSelected = true;
    bHaveCommand = false;
    ucLastBit = 0;
    SIM_Trace( SIM_TRACE_CS_LOW, 0, 0 );
}

void SPI_Deselect( void )
{
    bSelected = false;
    SIM_Trace( SIM_TRACE_CS_HIGH, 0, 0 );
}

/* One full-duplex byte: the chip's answer to ucTx. */
static uint8_t prvExchange( uint8_t ucTx )
{
    uint8_t ucReply = 0xFF;                 /* nobody drives MISO: reads as all ones */

    if( bSelected && ( eSimFault != SIM_FAULT_UNPLUGGED ) )
    {
        if( !bHaveCommand )
        {
            bHaveCommand = true;
            bReading = ( ucTx & IMU_SPI_READ ) != 0u;
            ucReg = ucTx & 0x7Fu;
            ucReply = 0;
        }
        else if( bReading )
        {
            ucReply = IMU_ReadReg( ucReg++ );
        }
        else
        {
            IMU_WriteReg( ucReg++, ucTx );
            ucReply = 0;
        }

        /* Wrong mode: sampled on the wrong edge, so everything is one bit late. */
        if( ( ulMode == 1u ) || ( ulMode == 2u ) )
        {
            uint8_t ucShifted = ( uint8_t ) ( ( ucLastBit << 7 ) | ( ucReply >> 1 ) );

            ucLastBit = ucReply & 1u;
            ucReply = ucShifted;
        }
    }

    SIM_Trace( SIM_TRACE_SPI, ucTx, ucReply );
    return ucReply;
}

void SPI_SendByte( uint8_t ucByte )
{
    ucRx = prvExchange( ucByte );
    ulStartTicks = SIM_Ticks();
    ulNeedTicks = BYTE_TICKS;
}

uint8_t SPI_GetByte( void )
{
    return ucRx;
}

uint32_t SPI_Status( void )
{
    bool bBusy = bDmaBusy || ( ( SIM_Ticks() - ulStartTicks ) < ulNeedTicks );

    return bBusy ? SPI_BUSY : 0u;
}

void SPI_StartDma( const uint8_t * pucTx, uint8_t * pucRx, size_t xLen )
{
    configASSERT( !bDmaBusy );
    configASSERT( ( xLen > 0u ) && ( xLen <= DMA_MAX_LEN ) );

    for( size_t i = 0; i < xLen; i++ )
    {
        ucDmaShadow[ i ] = prvExchange( pucTx[ i ] );
    }

    pucDmaRx = pucRx;
    xDmaLen = xLen;
    bDmaBusy = true;

    CMSDK_TIMER0->CTRL = 0;
    CMSDK_TIMER0->INTCLEAR = 1;
    CMSDK_TIMER0->RELOAD = xLen * BYTE_TICKS;
    CMSDK_TIMER0->VALUE = xLen * BYTE_TICKS;
    CMSDK_TIMER0->CTRL = CMSDK_TIMER_CTRL_EN_Msk | CMSDK_TIMER_CTRL_IRQEN_Msk;
}
