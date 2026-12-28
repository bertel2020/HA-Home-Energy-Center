<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/home_energy_center/brand/dark_logo@2x.png">
  <img src="custom_components/home_energy_center/brand/logo@2x.png" width="360" alt="Home Energy Center">
</picture>
</p>

<h1 align="center">Home Energy Center</h1>

<p align="center">
  The energy flow of your house as a page of its own in the Home Assistant sidebar, with planning, car charging and statistics.
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-Custom%20Integration-18BCF2.svg?logo=home-assistant&logoColor=white" alt="Home Assistant"></a>
  <a href="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/tests.yml"><img src="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/validate.yml"><img src="https://github.com/bertel2020/HA-Home-Energy-Center/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/bertel2020/HA-Home-Energy-Center" alt="License"></a>
</p>

<p align="center">
  <a href="https://buymeacoffee.com/bertel2020"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buy-me-a-coffee&logoColor=black" alt="Buy Me a Coffee"></a>
  <a href="https://ko-fi.com/bertel2020"><img src="https://img.shields.io/badge/Ko--fi-support-FF5E5B?logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://paypal.me/RobertoMartins"><img src="https://img.shields.io/badge/PayPal-donate-00457C?logo=paypal&logoColor=white" alt="PayPal"></a>
</p>

<p align="center"><em><a href="README.md">Deutsche Version</a></em></p>

The live energy flow of your home as a page of its own in the Home Assistant sidebar. Grid, solar, balcony solar, battery, wallbox and consumers stand around the house, joined by lines on which you can see the power flow. On top of that come planning, car charging and the balance, each with a sentence at the top that says what matters most.

> **Status:** Version 1.0.0.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/en/jetzt-dunkel.png">
  <img src="images/en/jetzt.png" width="900" alt="Page &quot;Now&quot; with the energy flow">
</picture>
</p>

## What it does

- **Now:** a sentence on where the power comes from and what it costs, below it the energy flow and a timeline from yesterday to tomorrow
- **Plan:** what runs next, with storage, car, appliances and electricity price on one time axis
- **Car:** charging by departure, sun, price or CO₂, with several wallboxes; alternatively evcc controls the wallbox
- **Battery, appliances, heat pump:** switching on surplus or in cheap hours, with load limit and §14a
- **Balance:** day, month, year and all, plus tariff comparison, prepayment check and year in review
- **Check and save:** device check, base load, plant check, car check and “What if”
- **Stay informed:** energy light, notices on the phone, weekly report and questions to Assist
- **No hardware connection of its own:** you assign your existing sensors, and control only goes through their entities
- **German and English**, light and dark, on desktop and phone

## Screenshots

<p align="center">
  <img src="images/en/planen.png" width="900" alt="Page &quot;Plan&quot;">
</p>

<p align="center">
  <img src="images/en/auto.png" width="900" alt="Page &quot;Car&quot;">
</p>

<p align="center">
  <img src="images/en/bilanz.png" width="900" alt="Balance for a month">
</p>

<p align="center">
  <img src="images/en/handy-jetzt.png" width="250" alt="&quot;Now&quot; on a phone">
  <img src="images/en/handy-auto.png" width="250" alt="&quot;Car&quot; on a phone">
  <img src="images/en/handy-bilanz.png" width="250" alt="Balance on a phone, dark">
</p>

The screenshots come from a test setup with made-up values.

## Installation

### Via the Marketplace (recommended)

[![Open the repository in My Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bertel2020&repository=HA-Home-Energy-Center&category=integration)
[![Add Home Energy Center to My Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=home_energy_center)

From Home Assistant 2026.11 the Marketplace (formerly HACS) is built in.

1. Use the first button to open the Home Energy Center repository in the Marketplace.
2. Choose **Install**. If Home Assistant asks for a restart under **Settings →
   Repairs**, restart.
3. If the setup does not open by itself, add the integration with the second
   button. Alternatively, in Home Assistant open **Settings →
   Devices & services → Add integration → Home Energy Center**.

If the first button does not work, under **Settings → Marketplace** choose
**Add from link** at the top right and enter
`https://github.com/bertel2020/HA-Home-Energy-Center`. For this Home
Assistant asks once for a sign-in to GitHub.

Before Home Assistant 2026.11 it works via [HACS](https://hacs.xyz): add the
repository under **Custom repositories** as category **Integration**,
download it and restart Home Assistant.

### Manual

Copy the directory `custom_components/home_energy_center` to
`/config/custom_components/home_energy_center` and restart Home
Assistant.

## Quick start

1. Install and add the integration; **Home Energy Center** appears in the sidebar.
2. Behind the gear at the top right, assign your sensors. Grid power is required; if the energy dashboard is set up, the page suggests the rest.
3. Save. The Home Energy Center only controls wallbox, battery and appliances once you assign their controls.

Home Assistant 2025.1 or newer is required. For the history, the sensors need a `state_class`.

## Documentation

| Topic | Content |
|---|---|
| [Features](DOKUMENTATION.en.md#features) | All pages and features in detail |
| [Setup](DOKUMENTATION.en.md#setup) | Every role and its sensors |
| [Card for the dashboard](DOKUMENTATION.en.md#card-for-the-dashboard) | Views and options of the Lovelace card |
| [Carrying out the charging plan automatically](DOKUMENTATION.en.md#carrying-out-the-charging-plan-automatically) | How the car is charged |
| [“Enough sun for the car” notification](DOKUMENTATION.en.md#enough-sun-for-the-car-notification) | Blueprints, voice assistant, energy light on a lamp |

## Privacy in short

- Everything is calculated inside your Home Assistant; no cloud or account is needed.
- The Home Energy Center only asks the internet if you switch on *Load past exchange prices*: at [Energy-Charts](https://energy-charts.info), with bidding zone and period, nothing else.
- Messages go through the notifications you have set up in Home Assistant.
- The diagnostics file redacts departures, calendar, weather, notifications and distances driven, not the names of your devices; look through it before sharing.

## Changelog

See [CHANGELOG.en.md](CHANGELOG.en.md).

## Disclaimer

Home Energy Center is a privately developed, free open-source project provided without warranty of any kind. Use is at your own risk. If you set it up to do so, the integration can switch and control the wallbox, battery storage, heat pump and appliances. Check its behaviour on your own installation before relying on it. It does not replace protective devices such as a fuse, nor the control box of your grid operator. Amounts and forecasts are estimates, not a bill. This is an unofficial project; product and company names are trademarks of their owners.

## Support

🏠 Your data stays with you. Do you like Home Energy Center?
It is a hobby project and stays free. You can help in three ways:

* ⭐ Star it on GitHub: this makes the project easier to find
* 🐞 Report a bug or an idea: as an [issue](https://github.com/bertel2020/HA-Home-Energy-Center/issues/new)
* ☕ Buy me a coffee: [Buy Me a Coffee](https://buymeacoffee.com/bertel2020) · [Ko-fi](https://ko-fi.com/bertel2020) · [PayPal](https://paypal.me/RobertoMartins)

🇩🇪 [Deutsche Version](README.md)

## License

This project is released under the [MIT License](LICENSE).
Copyright 2026 bertel2020.
