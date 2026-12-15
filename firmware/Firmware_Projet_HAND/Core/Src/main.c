/* USER CODE BEGIN Header */



/**



  ******************************************************************************



  * @file           : main.c



  * @brief          : Main program body



  ******************************************************************************



  * @attention



  *



  * Copyright (c) 2025 STMicroelectronics.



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



#include "usb_device.h"



/* Private includes ----------------------------------------------------------*/



/* USER CODE BEGIN Includes */



#include "usbd_cdc_if.h"



#include "stm32wbxx_ll_hsem.h"



#include "usbd_cdc.h"



#include <stdio.h>



/* USER CODE END Includes */



/* Private typedef -----------------------------------------------------------*/



/* USER CODE BEGIN PTD */



/* USER CODE END PTD */



/* Private define ------------------------------------------------------------*/



/* USER CODE BEGIN PD */



/* USER CODE END PD */



/* Private macro -------------------------------------------------------------*/



/* USER CODE BEGIN PM */



/* USER CODE END PM */



/* Private variables ---------------------------------------------------------*/



ADC_HandleTypeDef hadc1;



DMA_HandleTypeDef hdma_adc1;



IPCC_HandleTypeDef hipcc;



RTC_HandleTypeDef hrtc;



TIM_HandleTypeDef htim1;



TIM_HandleTypeDef htim2;



TIM_HandleTypeDef htim16;



/* USER CODE BEGIN PV */



uint16_t force= 0;



volatile uint16_t adc_ch0, adc_ch1, adc_ch2, adc_ch3;



uint32_t last_adc_time = 0;



/* DMA normal : une sequence de 4 conversions par declenchement TIM16 */



uint16_t adc_dma[4];



volatile uint8_t adc_busy = 0;



volatile uint32_t adc_samples = 0;



volatile uint32_t adc_missed = 0;



volatile uint32_t adc_errors = 0;



/* Batch de 16 acquisitions x 4 capteurs = 128 octets */



#define BATCH_SIZE 16



uint16_t adc_batch[2][BATCH_SIZE][4];



volatile uint8_t active_batch = 0;



volatile uint8_t batch_index = 0;



volatile uint8_t batch_ready = 0;



volatile uint8_t ready_batch_index = 0;



volatile uint32_t batches_ready = 0;



volatile uint32_t batches_dropped = 0;



/* Buffer USB persistant : ne pas reutiliser avant la fin du transfert USB */



static uint8_t usb_tx_buffer[128];



volatile uint32_t usb_busy_count = 0;



volatile uint32_t usb_batches_sent = 0;



/* File d'attente des batches BLE */



#define BLE_QUEUE_SIZE 16



#define BLE_BATCH_SAMPLES 30U
#define BLE_BATCH_BYTES 240U

/* Batch BLE independant de celui de l USB (16 acquisitions). */
static uint16_t ble_build_batch[BLE_BATCH_SAMPLES][4];
static volatile uint8_t ble_build_index = 0;

static uint16_t ble_queue[BLE_QUEUE_SIZE][BLE_BATCH_SAMPLES][4];



static volatile uint8_t ble_write_index = 0;



static volatile uint8_t ble_read_index = 0;



static volatile uint8_t ble_queue_count = 0;



volatile uint32_t ble_batches_dropped = 0;



volatile uint32_t ble_batches_taken = 0;



/* Active uniquement apres abonnement aux notifications Force_Data */

volatile uint8_t ble_stream_enabled = 0;



/* USER CODE END PV */



/* Private function prototypes -----------------------------------------------*/



void SystemClock_Config(void);



void PeriphCommonClock_Config(void);



static void MX_GPIO_Init(void);



static void MX_DMA_Init(void);



static void MX_TIM1_Init(void);



static void MX_ADC1_Init(void);



static void MX_TIM2_Init(void);



static void MX_IPCC_Init(void);



static void MX_RTC_Init(void);



static void MX_TIM16_Init(void);



static void MX_RF_Init(void);



/* USER CODE BEGIN PFP */



/* USER CODE END PFP */



/* Private user code ---------------------------------------------------------*/



/* USER CODE BEGIN 0 */



uint8_t ConvCompleted = 0;



void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *hadc)



{



    if (hadc->Instance != ADC1)



    {



        return;



    }



    /* Fin des 4 conversions transferees par DMA */



    adc_ch0 = adc_dma[0];



    adc_ch1 = adc_dma[1];



    adc_ch2 = adc_dma[2];



    adc_ch3 = adc_dma[3];



    /* Copie dans le batch de 16 acquisitions */



    adc_batch[active_batch][batch_index][0] = adc_ch0;



    adc_batch[active_batch][batch_index][1] = adc_ch1;



    adc_batch[active_batch][batch_index][2] = adc_ch2;



    adc_batch[active_batch][batch_index][3] = adc_ch3;



    batch_index++;



    adc_samples++;



    ConvCompleted = 1;



    /* Former 30 acquisitions BLE sans modifier le batch USB de 16. */
    if (ble_stream_enabled == 1U)
    {
        ble_build_batch[ble_build_index][0] = adc_ch0;
        ble_build_batch[ble_build_index][1] = adc_ch1;
        ble_build_batch[ble_build_index][2] = adc_ch2;
        ble_build_batch[ble_build_index][3] = adc_ch3;
        ble_build_index++;

        if (ble_build_index >= BLE_BATCH_SAMPLES)
        {
            ble_build_index = 0;

            if (ble_queue_count < BLE_QUEUE_SIZE)
            {
                for (uint32_t i = 0; i < BLE_BATCH_SAMPLES; i++)
                {
                    for (uint32_t j = 0; j < 4U; j++)
                    {
                        ble_queue[ble_write_index][i][j] = ble_build_batch[i][j];
                    }
                }
                ble_write_index = (ble_write_index + 1U) % BLE_QUEUE_SIZE;
                ble_queue_count++;
            }
            else
            {
                ble_batches_dropped++;
            }
        }
    }




    if (batch_index >= BATCH_SIZE)



    {



        batch_index = 0;





        /* Gestion du double buffer USB existant */



        if (batch_ready == 0)



        {



            ready_batch_index = active_batch;



            batch_ready = 1;



            batches_ready++;



            active_batch = 1 - active_batch;



        }



        else



        {



            batches_dropped++;



        }



    }



    adc_busy = 0;



}



void HAL_ADC_ErrorCallback(ADC_HandleTypeDef *hadc)



{



    if (hadc->Instance == ADC1)



    {



        adc_errors++;



        adc_busy = 0;



    }



}



/* USER CODE END 0 */



/**



  * @brief  The application entry point.



  * @retval int



  */



int main(void)



{



  /* USER CODE BEGIN 1 */



  /* USER CODE END 1 */



  /* MCU Configuration--------------------------------------------------------*/



  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */



  HAL_Init();



  /* Config code for STM32_WPAN (HSE Tuning must be done before system clock configuration) */



  MX_APPE_Config();



  /* USER CODE BEGIN Init */



  /* USER CODE END Init */



  /* Configure the system clock */



  SystemClock_Config();



  /* Configure the peripherals common clocks */



  PeriphCommonClock_Config();



  /* IPCC initialisation */



  MX_IPCC_Init();



  /* USER CODE BEGIN SysInit */



  __HAL_RCC_HSEM_CLK_ENABLE();



  if (LL_HSEM_1StepLock(HSEM, 5) != 0U)



  {



      Error_Handler();



  }



  /* USER CODE END SysInit */



  /* Initialize all configured peripherals */



  MX_GPIO_Init();



  MX_DMA_Init();



  MX_USB_Device_Init();



  MX_TIM1_Init();



  MX_ADC1_Init();



  MX_TIM2_Init();



  MX_RTC_Init();



  MX_TIM16_Init();



  MX_RF_Init();



  /* USER CODE BEGIN 2 */



  HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1);



  HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_3);



  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_1);



  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_3);



  /* USER CODE END 2 */



  /* Init code for STM32_WPAN */



  MX_APPE_Init();



  /* Infinite loop */



  /* USER CODE BEGIN WHILE */



  if (HAL_TIM_Base_Start_IT(&htim16) != HAL_OK)



  {



    Error_Handler();



  }



  while (1)



  {



    /* USER CODE END WHILE */



    MX_APPE_Process();



    /* USER CODE BEGIN 3 */



    /* Transmission du batch complet par USB CDC */



    if (batch_ready == 1U)



    {



        extern USBD_HandleTypeDef hUsbDeviceFS;



        USBD_CDC_HandleTypeDef *cdc =



            (USBD_CDC_HandleTypeDef *)hUsbDeviceFS.pClassData;



        /* L'USB doit avoir fini la transmission precedente. */



        if (cdc != NULL && cdc->TxState == 0U)



        {



            /* Copier les 128 octets dans un buffer USB independant. */



            const uint8_t *src = (const uint8_t *)adc_batch[ready_batch_index];



            for (int i = 0; i < 128; i++)



            {



                usb_tx_buffer[i] = src[i];



            }



            /* Liberer le buffer ADC seulement apres acceptation par USB. */



            if (CDC_Transmit_FS(usb_tx_buffer, sizeof(usb_tx_buffer)) == USBD_OK)



            {



                batch_ready = 0;



                usb_batches_sent++;



            }



            else



            {



                usb_busy_count++;



            }



        }



    }



    if (HAL_GetTick() - last_adc_time >= 50)



    {



        last_adc_time = HAL_GetTick();



        // Lecture des 4 canaux ADC



        // CH0 (PC0)



        // CH1 (PC1)



        // CH2 (PA0)



        // CH3 (PA1)



        // Les valeurs sont maintenant acquises par TIM16 + ADC + DMA.



        uint16_t adc[4];



        /* Copie coherente des dernieres valeurs acquises */



        uint32_t primask = __get_PRIMASK();



        __disable_irq();



        adc[0] = adc_ch0;



        adc[1] = adc_ch1;



        adc[2] = adc_ch2;



        adc[3] = adc_ch3;



        __set_PRIMASK(primask);



        // Transmission USB CDC



        // Les lignes ASCII C0=... ont ete supprimees : USB envoie desormais



        // exclusivement les batches binaires de 128 octets ci-dessus.



        // Mise à jour PWM



        uint16_t pwm[4];



        for (int i = 0; i < 4; i++)



        {



            if (adc[i] <= 2000)



            {



                pwm[i] = 0;



            }



            else



            {



                pwm[i] = (uint16_t)(



                    ((uint32_t)(adc[i] - 2000) * 65535U) / 2095U



                );



            }



        }



        __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, pwm[0]);



        __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_3, pwm[1]);



        __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, pwm[2]);



        __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_3, pwm[3]);



    }



  /* USER CODE END 3 */



  }



}



/**



  * @brief System Clock Configuration



  * @retval None



  */



void SystemClock_Config(void)



{



  RCC_OscInitTypeDef RCC_OscInitStruct = {0};



  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};



  /** Configure LSE Drive Capability



  */



  HAL_PWR_EnableBkUpAccess();



  __HAL_RCC_LSEDRIVE_CONFIG(RCC_LSEDRIVE_MEDIUMHIGH);



  /** Configure the main internal regulator output voltage



  */



  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);



  /** Initializes the RCC Oscillators according to the specified parameters



  * in the RCC_OscInitTypeDef structure.



  */



  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI|RCC_OSCILLATORTYPE_LSI1



                              |RCC_OSCILLATORTYPE_HSE|RCC_OSCILLATORTYPE_LSE



                              |RCC_OSCILLATORTYPE_MSI;



  RCC_OscInitStruct.HSEState = RCC_HSE_ON;



  RCC_OscInitStruct.LSEState = RCC_LSE_ON;



  RCC_OscInitStruct.HSIState = RCC_HSI_ON;



  RCC_OscInitStruct.MSIState = RCC_MSI_ON;



  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;



  RCC_OscInitStruct.MSICalibrationValue = RCC_MSICALIBRATION_DEFAULT;



  RCC_OscInitStruct.MSIClockRange = RCC_MSIRANGE_6;



  RCC_OscInitStruct.LSIState = RCC_LSI_ON;



  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;



  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_MSI;



  RCC_OscInitStruct.PLL.PLLM = RCC_PLLM_DIV1;



  RCC_OscInitStruct.PLL.PLLN = 32;



  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV2;



  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV2;



  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;



  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)



  {



    Error_Handler();



  }



  /** Configure the SYSCLKSource, HCLK, PCLK1 and PCLK2 clocks dividers



  */



  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK4|RCC_CLOCKTYPE_HCLK2



                              |RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK



                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;



  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;



  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;



  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;



  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;



  RCC_ClkInitStruct.AHBCLK2Divider = RCC_SYSCLK_DIV2;



  RCC_ClkInitStruct.AHBCLK4Divider = RCC_SYSCLK_DIV1;



  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_3) != HAL_OK)



  {



    Error_Handler();



  }



  /** Enable MSI Auto calibration



  */



  HAL_RCCEx_EnableMSIPLLMode();



}



/**



  * @brief Peripherals Common Clock Configuration



  * @retval None



  */



void PeriphCommonClock_Config(void)



{



  RCC_PeriphCLKInitTypeDef PeriphClkInitStruct = {0};



  /** Initializes the peripherals clock



  */



  PeriphClkInitStruct.PeriphClockSelection = RCC_PERIPHCLK_SMPS|RCC_PERIPHCLK_RFWAKEUP



                              |RCC_PERIPHCLK_USB|RCC_PERIPHCLK_ADC;



  PeriphClkInitStruct.PLLSAI1.PLLN = 24;



  PeriphClkInitStruct.PLLSAI1.PLLP = RCC_PLLP_DIV2;



  PeriphClkInitStruct.PLLSAI1.PLLQ = RCC_PLLQ_DIV2;



  PeriphClkInitStruct.PLLSAI1.PLLR = RCC_PLLR_DIV2;



  PeriphClkInitStruct.PLLSAI1.PLLSAI1ClockOut = RCC_PLLSAI1_USBCLK|RCC_PLLSAI1_ADCCLK;



  PeriphClkInitStruct.UsbClockSelection = RCC_USBCLKSOURCE_PLLSAI1;



  PeriphClkInitStruct.AdcClockSelection = RCC_ADCCLKSOURCE_PLLSAI1;



  PeriphClkInitStruct.RFWakeUpClockSelection = RCC_RFWKPCLKSOURCE_HSE_DIV1024;



  PeriphClkInitStruct.SmpsClockSelection = RCC_SMPSCLKSOURCE_HSE;



  PeriphClkInitStruct.SmpsDivSelection = RCC_SMPSCLKDIV_RANGE1;



  if (HAL_RCCEx_PeriphCLKConfig(&PeriphClkInitStruct) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN Smps */



  /* USER CODE END Smps */



}



/**



  * @brief ADC1 Initialization Function



  * @param None



  * @retval None



  */



static void MX_ADC1_Init(void)



{



  /* USER CODE BEGIN ADC1_Init 0 */



  /* USER CODE END ADC1_Init 0 */



  ADC_ChannelConfTypeDef sConfig = {0};



  /* USER CODE BEGIN ADC1_Init 1 */



  /* USER CODE END ADC1_Init 1 */



  /** Common config



  */



  hadc1.Instance = ADC1;



  hadc1.Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV1;



  hadc1.Init.Resolution = ADC_RESOLUTION_12B;



  hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;



  hadc1.Init.ScanConvMode = ADC_SCAN_ENABLE;



  hadc1.Init.EOCSelection = ADC_EOC_SEQ_CONV;



  hadc1.Init.LowPowerAutoWait = DISABLE;



  hadc1.Init.ContinuousConvMode = DISABLE;



  hadc1.Init.NbrOfConversion = 4;



  hadc1.Init.DiscontinuousConvMode = DISABLE;



  hadc1.Init.ExternalTrigConv = ADC_SOFTWARE_START;



  hadc1.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;



  hadc1.Init.DMAContinuousRequests = ENABLE;



  hadc1.Init.Overrun = ADC_OVR_DATA_PRESERVED;



  hadc1.Init.OversamplingMode = DISABLE;



  if (HAL_ADC_Init(&hadc1) != HAL_OK)



  {



    Error_Handler();



  }



  /** Configure Regular Channel



  */



  sConfig.Channel = ADC_CHANNEL_1;



  sConfig.Rank = ADC_REGULAR_RANK_1;



  sConfig.SamplingTime = ADC_SAMPLETIME_640CYCLES_5;



  sConfig.SingleDiff = ADC_SINGLE_ENDED;



  sConfig.OffsetNumber = ADC_OFFSET_NONE;



  sConfig.Offset = 0;



  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)



  {



    Error_Handler();



  }



  /** Configure Regular Channel



  */



  sConfig.Channel = ADC_CHANNEL_2;



  sConfig.Rank = ADC_REGULAR_RANK_2;



  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)



  {



    Error_Handler();



  }



  /** Configure Regular Channel



  */



  sConfig.Channel = ADC_CHANNEL_5;



  sConfig.Rank = ADC_REGULAR_RANK_3;



  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)



  {



    Error_Handler();



  }



  /** Configure Regular Channel



  */



  sConfig.Channel = ADC_CHANNEL_6;



  sConfig.Rank = ADC_REGULAR_RANK_4;



  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN ADC1_Init 2 */



  /* USER CODE END ADC1_Init 2 */



}



/**



  * @brief IPCC Initialization Function



  * @param None



  * @retval None



  */



static void MX_IPCC_Init(void)



{



  /* USER CODE BEGIN IPCC_Init 0 */



  /* USER CODE END IPCC_Init 0 */



  /* USER CODE BEGIN IPCC_Init 1 */



  /* USER CODE END IPCC_Init 1 */



  hipcc.Instance = IPCC;



  if (HAL_IPCC_Init(&hipcc) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN IPCC_Init 2 */



  /* USER CODE END IPCC_Init 2 */



}



/**



  * @brief RF Initialization Function



  * @param None



  * @retval None



  */



static void MX_RF_Init(void)



{



  /* USER CODE BEGIN RF_Init 0 */



  /* USER CODE END RF_Init 0 */



  /* USER CODE BEGIN RF_Init 1 */



  /* USER CODE END RF_Init 1 */



  /* USER CODE BEGIN RF_Init 2 */



  /* USER CODE END RF_Init 2 */



}



/**



  * @brief RTC Initialization Function



  * @param None



  * @retval None



  */



static void MX_RTC_Init(void)



{



  /* USER CODE BEGIN RTC_Init 0 */



  /* USER CODE END RTC_Init 0 */



  /* USER CODE BEGIN RTC_Init 1 */



  /* USER CODE END RTC_Init 1 */



  /** Initialize RTC Only



  */



  hrtc.Instance = RTC;



  hrtc.Init.HourFormat = RTC_HOURFORMAT_24;



  hrtc.Init.AsynchPrediv = CFG_RTC_ASYNCH_PRESCALER;



  hrtc.Init.SynchPrediv = CFG_RTC_SYNCH_PRESCALER;



  hrtc.Init.OutPut = RTC_OUTPUT_DISABLE;



  hrtc.Init.OutPutPolarity = RTC_OUTPUT_POLARITY_HIGH;



  hrtc.Init.OutPutType = RTC_OUTPUT_TYPE_OPENDRAIN;



  hrtc.Init.OutPutRemap = RTC_OUTPUT_REMAP_NONE;



  if (HAL_RTC_Init(&hrtc) != HAL_OK)



  {



    Error_Handler();



  }



  /** Enable the WakeUp



  */



  if (HAL_RTCEx_SetWakeUpTimer_IT(&hrtc, 0, RTC_WAKEUPCLOCK_RTCCLK_DIV16) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN RTC_Init 2 */



  /* USER CODE END RTC_Init 2 */



}



/**



  * @brief TIM1 Initialization Function



  * @param None



  * @retval None



  */



static void MX_TIM1_Init(void)



{



  /* USER CODE BEGIN TIM1_Init 0 */



  /* USER CODE END TIM1_Init 0 */



  TIM_ClockConfigTypeDef sClockSourceConfig = {0};



  TIM_MasterConfigTypeDef sMasterConfig = {0};



  TIM_OC_InitTypeDef sConfigOC = {0};



  TIM_BreakDeadTimeConfigTypeDef sBreakDeadTimeConfig = {0};



  /* USER CODE BEGIN TIM1_Init 1 */



  /* USER CODE END TIM1_Init 1 */



  htim1.Instance = TIM1;



  htim1.Init.Prescaler = 0;



  htim1.Init.CounterMode = TIM_COUNTERMODE_UP;



  htim1.Init.Period = 65535;



  htim1.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;



  htim1.Init.RepetitionCounter = 0;



  htim1.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;



  if (HAL_TIM_Base_Init(&htim1) != HAL_OK)



  {



    Error_Handler();



  }



  sClockSourceConfig.ClockSource = TIM_CLOCKSOURCE_INTERNAL;



  if (HAL_TIM_ConfigClockSource(&htim1, &sClockSourceConfig) != HAL_OK)



  {



    Error_Handler();



  }



  if (HAL_TIM_PWM_Init(&htim1) != HAL_OK)



  {



    Error_Handler();



  }



  sMasterConfig.MasterOutputTrigger = TIM_TRGO_RESET;



  sMasterConfig.MasterOutputTrigger2 = TIM_TRGO2_RESET;



  sMasterConfig.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;



  if (HAL_TIMEx_MasterConfigSynchronization(&htim1, &sMasterConfig) != HAL_OK)



  {



    Error_Handler();



  }



  sConfigOC.OCMode = TIM_OCMODE_PWM1;



  sConfigOC.Pulse = 0;



  sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;



  sConfigOC.OCNPolarity = TIM_OCNPOLARITY_HIGH;



  sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;



  sConfigOC.OCIdleState = TIM_OCIDLESTATE_RESET;



  sConfigOC.OCNIdleState = TIM_OCNIDLESTATE_RESET;



  if (HAL_TIM_PWM_ConfigChannel(&htim1, &sConfigOC, TIM_CHANNEL_1) != HAL_OK)



  {



    Error_Handler();



  }



  if (HAL_TIM_PWM_ConfigChannel(&htim1, &sConfigOC, TIM_CHANNEL_3) != HAL_OK)



  {



    Error_Handler();



  }



  sBreakDeadTimeConfig.OffStateRunMode = TIM_OSSR_DISABLE;



  sBreakDeadTimeConfig.OffStateIDLEMode = TIM_OSSI_DISABLE;



  sBreakDeadTimeConfig.LockLevel = TIM_LOCKLEVEL_OFF;



  sBreakDeadTimeConfig.DeadTime = 0;



  sBreakDeadTimeConfig.BreakState = TIM_BREAK_DISABLE;



  sBreakDeadTimeConfig.BreakPolarity = TIM_BREAKPOLARITY_HIGH;



  sBreakDeadTimeConfig.BreakFilter = 0;



  sBreakDeadTimeConfig.BreakAFMode = TIM_BREAK_AFMODE_INPUT;



  sBreakDeadTimeConfig.Break2State = TIM_BREAK2_DISABLE;



  sBreakDeadTimeConfig.Break2Polarity = TIM_BREAK2POLARITY_HIGH;



  sBreakDeadTimeConfig.Break2Filter = 0;



  sBreakDeadTimeConfig.Break2AFMode = TIM_BREAK_AFMODE_INPUT;



  sBreakDeadTimeConfig.AutomaticOutput = TIM_AUTOMATICOUTPUT_DISABLE;



  if (HAL_TIMEx_ConfigBreakDeadTime(&htim1, &sBreakDeadTimeConfig) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN TIM1_Init 2 */



  /* USER CODE END TIM1_Init 2 */



  HAL_TIM_MspPostInit(&htim1);



}



/**



  * @brief TIM2 Initialization Function



  * @param None



  * @retval None



  */



static void MX_TIM2_Init(void)



{



  /* USER CODE BEGIN TIM2_Init 0 */



  /* USER CODE END TIM2_Init 0 */



  TIM_ClockConfigTypeDef sClockSourceConfig = {0};



  TIM_MasterConfigTypeDef sMasterConfig = {0};



  TIM_OC_InitTypeDef sConfigOC = {0};



  /* USER CODE BEGIN TIM2_Init 1 */



  /* USER CODE END TIM2_Init 1 */



  htim2.Instance = TIM2;



  htim2.Init.Prescaler = 0;



  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;



  htim2.Init.Period = 65535;



  htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;



  htim2.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;



  if (HAL_TIM_Base_Init(&htim2) != HAL_OK)



  {



    Error_Handler();



  }



  sClockSourceConfig.ClockSource = TIM_CLOCKSOURCE_INTERNAL;



  if (HAL_TIM_ConfigClockSource(&htim2, &sClockSourceConfig) != HAL_OK)



  {



    Error_Handler();



  }



  if (HAL_TIM_PWM_Init(&htim2) != HAL_OK)



  {



    Error_Handler();



  }



  sMasterConfig.MasterOutputTrigger = TIM_TRGO_RESET;



  sMasterConfig.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;



  if (HAL_TIMEx_MasterConfigSynchronization(&htim2, &sMasterConfig) != HAL_OK)



  {



    Error_Handler();



  }



  sConfigOC.OCMode = TIM_OCMODE_PWM1;



  sConfigOC.Pulse = 0;



  sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;



  sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;



  if (HAL_TIM_PWM_ConfigChannel(&htim2, &sConfigOC, TIM_CHANNEL_1) != HAL_OK)



  {



    Error_Handler();



  }



  if (HAL_TIM_PWM_ConfigChannel(&htim2, &sConfigOC, TIM_CHANNEL_3) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN TIM2_Init 2 */



  /* USER CODE END TIM2_Init 2 */



  HAL_TIM_MspPostInit(&htim2);



}



/**



  * @brief TIM16 Initialization Function



  * @param None



  * @retval None



  */



static void MX_TIM16_Init(void)



{



  /* USER CODE BEGIN TIM16_Init 0 */



  /* USER CODE END TIM16_Init 0 */



  /* USER CODE BEGIN TIM16_Init 1 */



  /* USER CODE END TIM16_Init 1 */



  htim16.Instance = TIM16;



  htim16.Init.Prescaler = 63;



  htim16.Init.CounterMode = TIM_COUNTERMODE_UP;



  htim16.Init.Period = 199;



  htim16.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;



  htim16.Init.RepetitionCounter = 0;



  htim16.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;



  if (HAL_TIM_Base_Init(&htim16) != HAL_OK)



  {



    Error_Handler();



  }



  /* USER CODE BEGIN TIM16_Init 2 */



  /* USER CODE END TIM16_Init 2 */



}



/**



  * Enable DMA controller clock



  */



static void MX_DMA_Init(void)



{



  /* DMA controller clock enable */



  __HAL_RCC_DMAMUX1_CLK_ENABLE();



  __HAL_RCC_DMA1_CLK_ENABLE();



  /* DMA interrupt init */



  /* DMA1_Channel1_IRQn interrupt configuration */



  HAL_NVIC_SetPriority(DMA1_Channel1_IRQn, 0, 0);



  HAL_NVIC_EnableIRQ(DMA1_Channel1_IRQn);



}



/**



  * @brief GPIO Initialization Function



  * @param None



  * @retval None



  */



static void MX_GPIO_Init(void)



{



  /* USER CODE BEGIN MX_GPIO_Init_1 */



  /* USER CODE END MX_GPIO_Init_1 */



  /* GPIO Ports Clock Enable */



  __HAL_RCC_GPIOC_CLK_ENABLE();



  __HAL_RCC_GPIOA_CLK_ENABLE();



  /* USER CODE BEGIN MX_GPIO_Init_2 */



  /* USER CODE END MX_GPIO_Init_2 */



}



/* USER CODE BEGIN 4 */



/* Activation/desactivation par custom_app.c (notifications Force_Data). */

void HAND_BLE_SetStreaming(uint8_t enabled)

{

    uint32_t primask = __get_PRIMASK();

    __disable_irq();



    ble_stream_enabled = (enabled != 0U) ? 1U : 0U;



    /* Vider les anciens batches a chaque changement d'etat. */

    ble_write_index = 0;

    ble_read_index = 0;

    ble_queue_count = 0;



    ble_build_index = 0;



    if (ble_stream_enabled == 1U)

    {

        /* Compter uniquement les pertes pendant l'abonnement BLE. */

        ble_batches_dropped = 0;

        ble_batches_taken = 0;



    }



    __set_PRIMASK(primask);

}



uint8_t HAND_BLE_GetBatch(uint8_t *destination)



{



    if (destination == NULL)



    {



        return 0;



    }



    uint8_t result = 0;



    uint32_t primask = __get_PRIMASK();



    __disable_irq();



    if (ble_queue_count > 0)



    {



        const uint8_t *source =



            (const uint8_t *)ble_queue[ble_read_index];



        for (uint32_t i = 0; i < BLE_BATCH_BYTES; i++)



        {



            destination[i] = source[i];



        }



        ble_read_index =



            (ble_read_index + 1) % BLE_QUEUE_SIZE;



        ble_queue_count--;

        ble_batches_taken++;



        result = 1;



    }



    __set_PRIMASK(primask);



    return result;



}



void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)



{



    if (htim->Instance == TIM16)



    {



        if (adc_busy == 0)



        {



            adc_busy = 1;



            if (HAL_ADC_Start_DMA(&hadc1, (uint32_t *)adc_dma, 4) != HAL_OK)



            {



                adc_busy = 0;



                adc_missed++;



            }



        }



        else



        {



            adc_missed++;



        }



    }



}



/* USER CODE END 4 */



/**



  * @brief  This function is executed in case of error occurrence.



  * @retval None



  */



void Error_Handler(void)



{



  /* USER CODE BEGIN Error_Handler_Debug */



  /* User can add his own implementation to report the HAL error return state */



  __disable_irq();



  while (1)



  {



  }



  /* USER CODE END Error_Handler_Debug */



}



#ifdef USE_FULL_ASSERT



/**



  * @brief  Reports the name of the source file and the source line number



  *         where the assert_param error has occurred.



  * @param  file: pointer to the source file name



  * @param  line: assert_param error line source number



  * @retval None



  */



void assert_failed(uint8_t *file, uint32_t line)



{



  /* USER CODE BEGIN 6 */



  /* User can add his own implementation to report the file name and line number,



     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */



  /* USER CODE END 6 */



}



#endif /* USE_FULL_ASSERT */
