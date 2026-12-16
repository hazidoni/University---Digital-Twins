
# Seoul Bike Sharing – System Modelling

## 1. Modelling Purpose

The purpose of this project is to model hourly bicycle rental demand in Seoul and understand how it changes depending on the time of day, weather conditions, and service availability.

**Main Question:**

How does hourly bicycle rental demand change under different weather conditions and at different times of the day?

**What-If Questions:**

- How does rainfall affect bicycle rental demand?
- How does higher temperature influence the number of rentals?
- How does demand differ between rush hours and nighttime?
- What happens to completed rentals when the bike-sharing service is unavailable?

**Decision Later:**

The model could help bike-sharing operators understand demand patterns and make decisions about service availability.

### Possible What-If Scenarios

#### Scenario A – Rainy Day

**Question:** How does bicycle rental demand change when rainfall increases?

- **Changed variable:** Rainfall
- **Example:** Increase rainfall by 5 mm.
- **Other conditions:** Remain unchanged.

#### Scenario B – Higher Temperature

**Question:** How does bicycle rental demand change when temperature increases?

- **Changed variable:** Temperature
- **Example:** Increase temperature by 5 °C.
- **Other conditions:** Remain unchanged.

#### Scenario C – Rush Hour vs Night

**Question:** How does the hour of the day influence bicycle rental demand?

- **Changed variable:** Hour
- **Example:** Compare 08:00 and 23:00.
- **Other conditions:** Weather conditions remain unchanged.

#### Scenario D – Service Shutdown

**Question:** What happens to completed bicycle rentals when the service is unavailable?

- **Changed variable:** Functioning Day (Control)
- **Example:** Change the service status from 1 to 0.
- **Expected result:** Completed rentals become zero.

---

## 2. System Boundary

The system represents hourly bicycle rental demand and completed bicycle rentals in the Seoul bike-sharing service.

### Inside the System

- **Current rental demand:** B(t)
- **Demand dynamics:** Change in rental demand from one hour to the next.
- **Service operating status:** u(t), indicating whether the service is available.
- **Completed rentals:** Number of rentals that can occur when the service is operating.

### Outside the System

**External Factors:**

- Hour of the day: H(t)
- Temperature: T(t)
- Humidity: RH(t)
- Rainfall: R(t)
- Wind speed: W(t)

These factors influence rental demand but cannot be directly controlled by the bike-sharing operator.

**Control Input:**

- Service operating status: u(t), based on the `Functioning Day` variable.

### System Boundary Diagram

```text
               EXTERNAL FACTORS
        +----------------------------+
        | Hour                       |
        | Temperature                |
        | Humidity                   |
        | Rainfall                   |
        | Wind Speed                 |
        +----------------------------+
                      |
                      v
     +------------------------------------+
     |      SEOUL BIKE SHARING SYSTEM     |
     |                                    |
     |  State: Current Rental Demand      |
     |  Control: Service Operating Status |
     |  Process: Hourly Demand Update     |
     |                                    |
     +------------------------------------+
                      |
                      v
        +----------------------------+
        | OUTPUT / OBSERVATION       |
        | Hourly Rented Bike Count   |
        +----------------------------+
```

---

## 3. Variable Classification

The model variables are classified into five categories: State, Control, Disturbance, Parameters, and Observation.

| Symbol | Category | Variable | Description |
|---|---|---|---|
| x(t) | State | Current hourly rental demand | Represents the current demand level and carries information to the next hour |
| u(t) | Control | Functioning Day | Determines whether the bike-sharing service is operating |
| d(t) | Disturbance | Hour, Temperature, Humidity, Rainfall, Wind Speed | External factors influencing rental demand |
| θ | Parameters | Demand and weather-effect coefficients | Describe how the external factors affect demand |
| y(t) | Observation | Rented Bike Count | Actual number of completed bicycle rentals per hour |

### State (x) – What Describes the System Now?

**B(t): Current hourly bicycle rental demand**

The state variable represents the current level of bicycle rental demand.

The model assumes that the current demand influences the demand in the following hour.

### Control (u) – What Can We Deliberately Change?

**u(t): Bike-sharing service operating status**

The control variable is based on the `Functioning Day` column in the dataset.

- **u(t) = 1:** The bike-sharing service is operating.
- **u(t) = 0:** The bike-sharing service is unavailable.

In our model, the service operating status is treated as a control input that the operator can change.

### Disturbances (d) – What Affects the System but Is Not Controlled?

The disturbance vector is:

**d(t) = [H(t), T(t), RH(t), R(t), W(t)]**

Where:

- **H(t):** Hour of the day (0–23)
- **T(t):** Outdoor temperature (°C)
- **RH(t):** Relative humidity (%)
- **R(t):** Rainfall (mm)
- **W(t):** Wind speed (m/s)

The hour of the day is included because bicycle rental demand may vary significantly between morning, afternoon, and nighttime.

### Parameters (θ) – What Characterizes the Behaviour?

The parameter vector is:

**θ = [α, β, γ, δ, ε]**

| Parameter | Description |
|---|---|
| α | Hour-of-day effect coefficient |
| β | Temperature effect coefficient |
| γ | Humidity effect coefficient |
| δ | Rainfall effect coefficient |
| ε | Wind speed effect coefficient |

These parameters describe how strongly each external factor influences rental demand.

Their numerical values have not yet been determined.

### Observation (y) – What Can We Measure?

**y(t): Actual hourly rented bicycle count**

The observation is based on the `Rented Bike Count` column in the dataset.

It represents the number of completed bicycle rentals recorded during each hour.

The dataset also provides the hour of the day, weather measurements, and service operating status.

---

## 4. State and Memory

The model uses the current hourly rental demand as its state variable.

**Why is rental demand a state?**

The model assumes that demand in the current hour influences demand in the next hour.

For example, high demand during the morning commuting period may continue into the following hour.

However, demand also changes according to the hour of the day and weather conditions.

Therefore, the next state depends on:

- Current rental demand
- Hour of the day
- Temperature
- Humidity
- Rainfall
- Wind speed

The current demand carries information from one time step to the next.

---

## 5. Dynamic System Mapping

### General Dynamic System Model

The general state equation is:

**x(t+1) = f(x(t), u(t), d(t), θ)**

The observation equation is:

**y(t) = g(x(t), u(t))**

### Mapping to the Seoul Bike Sharing System

The state equation becomes:

**B(t+1) = f(B(t), u(t), [H(t), T(t), RH(t), R(t), W(t)], [α, β, γ, δ, ε])**

Where:

| Symbol | Meaning |
|---|---|
| B(t) | Current hourly rental demand |
| B(t+1) | Rental demand in the next hour |
| u(t) | Service operating status (0 or 1) |
| H(t) | Hour of the day |
| T(t) | Temperature (°C) |
| RH(t) | Relative humidity (%) |
| R(t) | Rainfall (mm) |
| W(t) | Wind speed (m/s) |
| α | Hour-of-day effect coefficient |
| β | Temperature effect coefficient |
| γ | Humidity effect coefficient |
| δ | Rainfall effect coefficient |
| ε | Wind speed effect coefficient |

### Observation Mapping

The model distinguishes between bicycle rental demand and completed rentals.

Demand represents the number of rentals people would like to make, while completed rentals depend on whether the service is operating.

A simple observation relationship is:

**y(t) = u(t) × B(t)**

Therefore:

- If **u(t) = 0**, then **y(t) = 0**.
- If **u(t) = 1**, then **y(t) = B(t)**.

The measured observation is the `Rented Bike Count` recorded in the dataset.

---

## 6. Answers to the Design Questions

### 1. What is inside the system?

The system includes the current hourly bicycle rental demand, its changes over time, the service operating status, and the resulting completed rentals.

### 2. What affects the system from outside?

The system is affected by the hour of the day, temperature, humidity, rainfall, and wind speed.

These variables influence rental demand but are not controlled by the operator.

### 3. Which quantity carries memory from one hour to the next?

The state variable **B(t)** represents current hourly rental demand.

The model assumes that the current demand influences demand in the next hour, together with the external conditions.

### 4. What can we control?

We can control the operating status of the bike-sharing service through **u(t)**.

The service can be operating (**u = 1**) or unavailable (**u = 0**).

### 5. Which coefficients describe the behaviour?

The model uses five parameters:

- **α:** Effect of the hour of the day
- **β:** Effect of temperature
- **γ:** Effect of humidity
- **δ:** Effect of rainfall
- **ε:** Effect of wind speed

The parameter vector is:

**θ = [α, β, γ, δ, ε]**

### 6. What can actually be measured?

The Seoul Bike Sharing dataset provides:

- Actual hourly rented bicycle count
- Hour of the day
- Temperature
- Humidity
- Rainfall
- Wind speed
- Functioning Day (service operating status)

The measured `Rented Bike Count` is the observation **y(t)**.

The underlying rental demand **B(t)** is not directly measured when the service is unavailable.
