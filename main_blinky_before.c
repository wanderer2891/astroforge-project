/* Phase 1, step 3: reproduce priority inversion (Mars Pathfinder, 1997).
 * Three tasks share the CPU; Low and High share one resource (think: the SPI bus).
 * Set USE_MUTEX to 0 (binary semaphore, no protection against inversion)
 * or 1 (mutex, with priority inheritance), rebuild and compare. */
#include <stdio.h>
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"


#define USE_MUTEX        1


#define LOW_PRIORITY     ( tskIDLE_PRIORITY + 1 )
#define MED_PRIORITY     ( tskIDLE_PRIORITY + 2 )
#define HIGH_PRIORITY    ( tskIDLE_PRIORITY + 3 )
#define CYCLE_MS         1000


static SemaphoreHandle_t xBusLock = NULL;   /* protects the shared "bus" */


/* Burn roughly 'ms' milliseconds of CPU time. Only ticks seen while this task
 * is actually running are counted, so time spent preempted doesn't count. */
static void prvBusyMs( uint32_t ms )
{
    TickType_t xLast = xTaskGetTickCount();
    uint32_t ulDone = 0;


    while( ulDone < ms )
    {
        TickType_t xNow = xTaskGetTickCount();
        if( xNow != xLast )
        {
            ulDone++;
            xLast = xNow;
        }
    }
}


/* Low: at t = 0 of each cycle, takes the bus and uses it for 50 ms. */
static void prvLowTask( void * pvParameters )
{
    ( void ) pvParameters;
    TickType_t xWake = xTaskGetTickCount();


    for( ; ; )
    {
        xSemaphoreTake( xBusLock, portMAX_DELAY );
        prvBusyMs( 50 );
        xSemaphoreGive( xBusLock );
        vTaskDelayUntil( &xWake, pdMS_TO_TICKS( CYCLE_MS ) );
    }
}


/* High: at t = 10 ms, needs the bus. Measures how long it had to wait. */
static void prvHighTask( void * pvParameters )
{
    ( void ) pvParameters;
    TickType_t xWake = xTaskGetTickCount();
    vTaskDelay( pdMS_TO_TICKS( 10 ) );
    xWake += pdMS_TO_TICKS( 10 );


    for( ; ; )
    {
        TickType_t xAsked = xTaskGetTickCount();
        xSemaphoreTake( xBusLock, portMAX_DELAY );
        TickType_t xGot = xTaskGetTickCount();
        xSemaphoreGive( xBusLock );


        printf( "t=%u High waited %u ms for the bus (USE_MUTEX=%d)\r\n",
                ( unsigned ) xAsked, ( unsigned ) ( xGot - xAsked ), USE_MUTEX );


        vTaskDelayUntil( &xWake, pdMS_TO_TICKS( CYCLE_MS ) );
    }
}


/* Medium: at t = 20 ms, does 200 ms of unrelated work. Never touches the bus. */
static void prvMedTask( void * pvParameters )
{
    ( void ) pvParameters;
    TickType_t xWake = xTaskGetTickCount();
    vTaskDelay( pdMS_TO_TICKS( 20 ) );
    xWake += pdMS_TO_TICKS( 20 );


    for( ; ; )
    {
        prvBusyMs( 200 );
        vTaskDelayUntil( &xWake, pdMS_TO_TICKS( CYCLE_MS ) );
    }
}


void main_blinky( void )
{
#if ( USE_MUTEX == 1 )
    xBusLock = xSemaphoreCreateMutex();          /* has priority inheritance */
#else
    xBusLock = xSemaphoreCreateBinary();         /* no priority inheritance */
    xSemaphoreGive( xBusLock );                  /* binary semaphores start empty */
#endif
    configASSERT( xBusLock != NULL );


    xTaskCreate( prvLowTask,  "Low",  configMINIMAL_STACK_SIZE,     NULL, LOW_PRIORITY,  NULL );
    xTaskCreate( prvMedTask,  "Med",  configMINIMAL_STACK_SIZE,     NULL, MED_PRIORITY,  NULL );
    xTaskCreate( prvHighTask, "High", configMINIMAL_STACK_SIZE * 2, NULL, HIGH_PRIORITY, NULL );


    vTaskStartScheduler();


    for( ; ; )
    {
    }
}
