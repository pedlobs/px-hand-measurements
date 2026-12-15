/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file    App/custom_app.c
  * @author  MCD Application Team
  * @brief   Custom Example Application (Server)
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "app_common.h"
#include "dbg_trace.h"
#include "ble.h"
#include "custom_app.h"
#include "custom_stm.h"
#include "stm32_seq.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "app_conf.h"
#include "hw.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
typedef struct
{
  /* HAND_Sensor_Service */
  uint8_t               Force_Notification_Status;
  /* USER CODE BEGIN CUSTOM_APP_Context_t */

  /* USER CODE END CUSTOM_APP_Context_t */

  uint16_t              ConnectionHandle;
} Custom_App_Context_t;

/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private defines ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* USER CODE END PD */

/* Private macros -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
/**
 * START of Section BLE_APP_CONTEXT
 */

static Custom_App_Context_t Custom_App_Context;

/**
 * END of Section BLE_APP_CONTEXT
 */

uint8_t UpdateCharData[512];
uint8_t NotifyCharData[512];
uint16_t Connection_Handle;
/* USER CODE BEGIN PV */
static uint8_t HandTimerId;

/* Variables ADC de main.c, gardees pour compatibilite du projet. */
extern volatile uint16_t adc_ch0;
extern volatile uint16_t adc_ch1;
extern volatile uint16_t adc_ch2;
extern volatile uint16_t adc_ch3;

/* Compteurs de diagnostic accessibles depuis CubeIDE / Expressions. */
volatile uint32_t ble_update_success = 0;
volatile uint32_t ble_update_failed = 0;
volatile uint8_t ble_last_error = 0;
volatile uint32_t ble_notify_complete = 0;

/* Batch conserve dans NotifyCharData jusqu'a acceptation par la pile. */
static uint8_t ble_batch_pending = 0;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
/* HAND_Sensor_Service */
static void Custom_Force_Update_Char(void);
static void Custom_Force_Send_Notification(void);

/* USER CODE BEGIN PFP */
static void Hand_Timer_Callback(void);
extern uint8_t HAND_BLE_GetBatch(uint8_t *destination);
extern void HAND_BLE_SetStreaming(uint8_t enabled);
/* USER CODE END PFP */

/* Functions Definition ------------------------------------------------------*/
void Custom_STM_App_Notification(Custom_STM_App_Notification_evt_t *pNotification)
{
  /* USER CODE BEGIN CUSTOM_STM_App_Notification_1 */

  /* USER CODE END CUSTOM_STM_App_Notification_1 */
  switch (pNotification->Custom_Evt_Opcode)
  {
    /* USER CODE BEGIN CUSTOM_STM_App_Notification_Custom_Evt_Opcode */

    /* USER CODE END CUSTOM_STM_App_Notification_Custom_Evt_Opcode */

    /* HAND_Sensor_Service */
    case CUSTOM_STM_FORCE_READ_EVT:
      /* USER CODE BEGIN CUSTOM_STM_FORCE_READ_EVT */

      /* USER CODE END CUSTOM_STM_FORCE_READ_EVT */
      break;

    case CUSTOM_STM_FORCE_NOTIFY_ENABLED_EVT:
      /* USER CODE BEGIN CUSTOM_STM_FORCE_NOTIFY_ENABLED_EVT */
      Custom_App_Context.Force_Notification_Status = 1;
      ble_batch_pending = 0;
      ble_update_success = 0;
      ble_update_failed = 0;
      ble_last_error = 0;
      ble_notify_complete = 0;
      HAND_BLE_SetStreaming(1);
      /* USER CODE END CUSTOM_STM_FORCE_NOTIFY_ENABLED_EVT */
      break;

    case CUSTOM_STM_FORCE_NOTIFY_DISABLED_EVT:
      /* USER CODE BEGIN CUSTOM_STM_FORCE_NOTIFY_DISABLED_EVT */
      Custom_App_Context.Force_Notification_Status = 0;
      ble_batch_pending = 0;
      HAND_BLE_SetStreaming(0);
      /* USER CODE END CUSTOM_STM_FORCE_NOTIFY_DISABLED_EVT */
      break;

    case CUSTOM_STM_NOTIFICATION_COMPLETE_EVT:
      /* USER CODE BEGIN CUSTOM_STM_NOTIFICATION_COMPLETE_EVT */
      /* Diagnostic uniquement : ne pas bloquer sur cet evenement. */
      ble_notify_complete++;
      /* USER CODE END CUSTOM_STM_NOTIFICATION_COMPLETE_EVT */
      break;

    default:
      /* USER CODE BEGIN CUSTOM_STM_App_Notification_default */

      /* USER CODE END CUSTOM_STM_App_Notification_default */
      break;
  }
  /* USER CODE BEGIN CUSTOM_STM_App_Notification_2 */

  /* USER CODE END CUSTOM_STM_App_Notification_2 */
  return;
}

void Custom_APP_Notification(Custom_App_ConnHandle_Not_evt_t *pNotification)
{
  /* USER CODE BEGIN CUSTOM_APP_Notification_1 */

  /* USER CODE END CUSTOM_APP_Notification_1 */

  switch (pNotification->Custom_Evt_Opcode)
  {
    /* USER CODE BEGIN CUSTOM_APP_Notification_Custom_Evt_Opcode */

    /* USER CODE END P2PS_CUSTOM_Notification_Custom_Evt_Opcode */
    case CUSTOM_CONN_HANDLE_EVT :
      /* USER CODE BEGIN CUSTOM_CONN_HANDLE_EVT */
      Custom_App_Context.ConnectionHandle = pNotification->ConnectionHandle;
      /* USER CODE END CUSTOM_CONN_HANDLE_EVT */
      break;

    case CUSTOM_DISCON_HANDLE_EVT :
      /* USER CODE BEGIN CUSTOM_DISCON_HANDLE_EVT */
      Custom_App_Context.ConnectionHandle = 0xFFFF;
      Custom_App_Context.Force_Notification_Status = 0;
      ble_batch_pending = 0;
      HAND_BLE_SetStreaming(0);
      /* USER CODE END CUSTOM_DISCON_HANDLE_EVT */
      break;

    default:
      /* USER CODE BEGIN CUSTOM_APP_Notification_default */

      /* USER CODE END CUSTOM_APP_Notification_default */
      break;
  }

  /* USER CODE BEGIN CUSTOM_APP_Notification_2 */

  /* USER CODE END CUSTOM_APP_Notification_2 */

  return;
}

void Custom_APP_Init(void)
{
  /* USER CODE BEGIN CUSTOM_APP_Init */
  Custom_App_Context.ConnectionHandle = 0xFFFF;
  Custom_App_Context.Force_Notification_Status = 0;
  HAND_BLE_SetStreaming(0);

  UTIL_SEQ_RegTask(1 << CFG_TASK_HAND_FORCE_ID,
                   UTIL_SEQ_RFU,
                   Custom_Force_Send_Notification);

  HW_TS_Create(CFG_TIM_PROC_ID_ISR,
               &HandTimerId,
               hw_ts_Repeated,
               Hand_Timer_Callback);

  /* Garder la periodicite du test BLE precedent. */
  HW_TS_Start(HandTimerId, 1000 / CFG_TS_TICK_VAL);
  /* USER CODE END CUSTOM_APP_Init */
  return;
}

/* USER CODE BEGIN FD */

/* USER CODE END FD */

/*************************************************************
 *
 * LOCAL FUNCTIONS
 *
 *************************************************************/

/* HAND_Sensor_Service */
__USED void Custom_Force_Update_Char(void) /* Property Read */
{
  uint8_t updateflag = 0;

  /* USER CODE BEGIN Force_UC_1*/

  /* USER CODE END Force_UC_1*/

  if (updateflag != 0)
  {
    Custom_STM_App_Update_Char(CUSTOM_STM_FORCE, (uint8_t *)UpdateCharData);
  }

  /* USER CODE BEGIN Force_UC_Last*/

  /* USER CODE END Force_UC_Last*/
  return;
}

void Custom_Force_Send_Notification(void) /* Property Notification */
{
  uint8_t updateflag = 0;

  /* USER CODE BEGIN Force_NS_1*/
  if (Custom_App_Context.Force_Notification_Status == 1 &&
      Custom_App_Context.ConnectionHandle != 0xFFFF)
  {
    /* Un batch = 16 acquisitions x 4 canaux x 2 octets = 128 octets. */
    if (ble_batch_pending == 0U)
    {
      if (HAND_BLE_GetBatch(NotifyCharData) == 1U)
      {
        /* Garder ce batch et retenter si la pile refuse la mise a jour. */
        ble_batch_pending = 1U;
      }
    }

    if (ble_batch_pending == 1U)
    {
      updateflag = 1U;
    }
  }
  /* USER CODE END Force_NS_1*/

  if (updateflag != 0)
  {
    tBleStatus status = Custom_STM_App_Update_Char(
        CUSTOM_STM_FORCE, (uint8_t *)NotifyCharData);

    if (status == BLE_STATUS_SUCCESS)
    {
      ble_update_success++;
      /* La pile a accepte la mise a jour : batch suivant au prochain cycle. */
      ble_batch_pending = 0U;
    }
    else
    {
      /* Ne pas perdre le batch : il sera reessaye au prochain timer. */
      ble_update_failed++;
      ble_last_error = (uint8_t)status;
    }
  }

  /* USER CODE BEGIN Force_NS_Last*/

  /* USER CODE END Force_NS_Last*/

  return;
}

/* USER CODE BEGIN FD_LOCAL_FUNCTIONS*/
static void Hand_Timer_Callback(void)
{
  UTIL_SEQ_SetTask(1 << CFG_TASK_HAND_FORCE_ID, CFG_SCH_PRIO_0);
}
/* USER CODE END FD_LOCAL_FUNCTIONS*/
