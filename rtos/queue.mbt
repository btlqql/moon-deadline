///|
pub fn Kernel::queue(self : Kernel, id : Int32, capacity : Int32) -> Int32 {
  if id < 0 ||
    id >= 4 ||
    capacity < 1 ||
    capacity > 16 ||
    self.queue_cap[id] != 0 {
    return -1
  }
  self.queue_cap[id] = capacity
  0
}

///|
fn push_word(k : Kernel, id : Int32, value : Int32) -> Unit {
  let pos = (k.queue_head[id] + k.queue_count[id]) % k.queue_cap[id]
  k.queue_data[id * 16 + pos] = value
  k.queue_count[id] += 1
}

///|
fn deliver_waiting(k : Kernel, id : Int32, value : Int32) -> Bool {
  let receiver = waiter(k, 5, id)
  if receiver < 0 {
    return false
  }
  k.mail[receiver] = value
  k.mail_source[receiver] = id
  wake(k, receiver, 0)
  true
}

///|
pub fn Kernel::send(
  self : Kernel,
  task : Int32,
  id : Int32,
  value : Int32,
  timeout : Int32,
) -> Int32 {
  if !valid_task(self, task) ||
    !runnable(self, task) ||
    id < 0 ||
    id >= 4 ||
    self.queue_cap[id] == 0 ||
    timeout < -1 ||
    timeout > 1000000 {
    return -1
  }
  if deliver_waiting(self, id, value) {
    self.result[task] = 0
    return 0
  }
  if self.queue_count[id] < self.queue_cap[id] {
    push_word(self, id, value)
    self.result[task] = 0
    return 0
  }
  self.wait_value[task] = value
  block(self, task, 4, id, timeout)
}
// External interrupt producer, bounded and nonblocking, with the same wake path.

///|
pub fn Kernel::send_isr(self : Kernel, id : Int32, value : Int32) -> Int32 {
  if id < 0 || id >= 4 || self.queue_cap[id] == 0 {
    return -1
  }
  if deliver_waiting(self, id, value) {
    return 0
  }
  if self.queue_count[id] == self.queue_cap[id] {
    return -3
  }
  push_word(self, id, value)
  0
}

///|
pub fn Kernel::receive(
  self : Kernel,
  task : Int32,
  id : Int32,
  timeout : Int32,
) -> Int32 {
  if !valid_task(self, task) ||
    !runnable(self, task) ||
    id < 0 ||
    id >= 4 ||
    self.queue_cap[id] == 0 ||
    timeout < -1 ||
    timeout > 1000000 {
    return -1
  }
  if self.queue_count[id] > 0 {
    dequeue(self, task, id)
    return 0
  }
  block(self, task, 5, id, timeout)
}

///|
fn dequeue(k : Kernel, task : Int32, id : Int32) -> Unit {
  k.mail[task] = k.queue_data[id * 16 + k.queue_head[id]]
  k.mail_source[task] = id
  k.queue_head[id] = (k.queue_head[id] + 1) % k.queue_cap[id]
  k.queue_count[id] -= 1
  let sender = waiter(k, 4, id)
  if sender >= 0 {
    push_word(k, id, k.wait_value[sender])
    wake(k, sender, 0)
  }
  k.result[task] = 0
}

///|
/// Receive one word from a nonempty subset of the four queues.
/// Bit n selects queue n. Every selected queue must be configured.
/// When several already have data, the lowest queue ID wins. Otherwise
/// the first eligible send completes the entire wait under the port lock.
pub fn Kernel::receive_any(
  self : Kernel,
  task : Int32,
  mask : Int32,
  timeout : Int32,
) -> Int32 {
  if !valid_task(self, task) ||
    !runnable(self, task) ||
    mask < 1 ||
    mask > 15 ||
    timeout < -1 ||
    timeout > 1000000 {
    return -1
  }
  let mut selected = -1
  for id in 0..<4 {
    if (mask & (1 << id)) != 0 {
      if self.queue_cap[id] == 0 {
        return -1
      }
      if selected < 0 && self.queue_count[id] > 0 {
        selected = id
      }
    }
  }
  if selected >= 0 {
    dequeue(self, task, selected)
    return 0
  }
  block(self, task, 6, mask, timeout)
}

///|
/// Queue of the last successful receive, or -1 before the first delivery.
/// Failed polls and timeouts preserve both the source and the word.
pub fn Kernel::received_from(self : Kernel, task : Int32) -> Int32 {
  if task < 0 || task >= 16 {
    -1
  } else {
    self.mail_source[task]
  }
}

///|
pub fn Kernel::queue_size(self : Kernel, id : Int32) -> Int32 {
  if id < 0 || id >= 4 || self.queue_cap[id] == 0 {
    -1
  } else {
    self.queue_count[id]
  }
}
