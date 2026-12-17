!* ce_region_measurement.f90 COPYRIGHT FUJITSU LIMITED 2026 *!
! SPDX-License-Identifier: Apache-2.0

module ce_region_measurement_mod
  use, intrinsic :: iso_c_binding
  implicit none

  interface
    subroutine ce_perf_ctl_init() bind(C, name="ce_perf_ctl_init")
    end subroutine ce_perf_ctl_init

    subroutine ce_perf_ctl_enable() bind(C, name="ce_perf_ctl_enable")
    end subroutine ce_perf_ctl_enable

    subroutine ce_perf_ctl_disable() bind(C, name="ce_perf_ctl_disable")
    end subroutine ce_perf_ctl_disable

    subroutine ce_perf_ctl_finalize() bind(C, name="ce_perf_ctl_finalize")
    end subroutine ce_perf_ctl_finalize
  end interface

end module ce_region_measurement_mod

