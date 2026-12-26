///|
test "select validates the whole set, preserves FIFO and refills from one sender" {
  let k = Kernel::new()
  ignore(k.create(1, 1))
  ignore(k.create(2, 2))
  ignore(k.queue(0, 1))
  ignore(k.queue(3, 2))
  assert_eq(k.send_isr(3, 30), 0)
  assert_eq(k.send_isr(0, 10), 0)
  assert_eq(k.send(2, 0, 11, -1), 1)
  for mask in [-1, 0, 3, 13, 16] {
    assert_eq(k.receive_any(1, mask, 0), -1)
    assert_eq(k.received_from(1), -1)
    assert_eq(k.completion(2), 1)
  }
  assert_eq(k.receive_any(1, 9, 1000001), -1)
  for word in [10, 11, 30] {
    assert_eq(k.receive_any(1, 9, 0), 0)
    assert_eq(k.received_from(1), if word == 30 { 3 } else { 0 })
    assert_eq(k.received(1), word)
    assert_eq(k.completion(2), 0)
  }
  assert_eq(k.receive_any(1, 9, 0), -3)
  assert_eq(k.received_from(1), 3)
  assert_eq(k.received(1), 30)
}

///|
test "a selector competes with a single receiver using inherited priority" {
  let k = Kernel::new()
  for id in 1..<4 {
    ignore(k.create(id, id * 4))
  }
  ignore(k.mutex(0))
  ignore(k.queue(0, 1))
  ignore(k.queue(1, 1))
  ignore(k.lock(3, 0, -1))
  ignore(k.receive(2, 0, -1))
  assert_eq(k.receive_any(3, 3, -1), 1)
  assert_eq(k.lock(1, 0, -1), 1)
  assert_eq(k.send_isr(0, 70), 0)
  assert_eq(k.received_from(3), 0)
  assert_eq(k.received(3), 70)
  assert_eq(k.completion(2), 1)
  assert_eq(k.send_isr(1, 71), 0)
  assert_eq(k.queue_size(1), 1)
  assert_eq(k.send(3, 0, 72, 0), 0)
  assert_eq(k.received_from(2), 0)
  assert_eq(k.received(2), 72)
  assert_eq(k.received(3), 70)
}

///|
test "select timeout across tick wrap and exit remove every subscription" {
  let k = Kernel::new()
  ignore(k.create(1, 2))
  ignore(k.queue(1, 1))
  ignore(k.queue(3, 1))
  k.clock = 4294967295L
  assert_eq(k.receive_any(1, 10, 2), 1)
  assert_eq(k.receive_any(1, 2, -1), -1)
  ignore(k.advance(1))
  assert_eq(k.completion(1), 1)
  ignore(k.advance(1))
  assert_eq(k.completion(1), -2)
  assert_eq(k.send_isr(3, 12), 0)
  assert_eq(k.received_from(1), -1)
  assert_eq(k.receive_any(1, 10, 0), 0)
  assert_eq(k.receive_any(1, 10, -1), 1)
  assert_eq(k.exit_task(1), 0)
  assert_eq(k.send_isr(1, 13), 0)
  assert_eq(k.create(1, 3), 0)
  assert_eq(k.received_from(1), -1)
  assert_eq(k.receive(1, 1, 0), 0)
  assert_eq(k.received(1), 13)
}

///|
test "all 3600 pairs of selectors and ordered arrivals agree with a mailbox model" {
  // Reference uses two pending subscriptions and simple lists of messages.
  // Both tasks wait before delivery. No new wait is registered after a win.
  for first in 1..<16 {
    for second in 1..<16 {
      for a in 0..<4 {
        for b in 0..<4 {
          let k = Kernel::new()
          for q in 0..<4 {
            ignore(k.queue(q, 2))
          }
          ignore(k.create(1, 1))
          ignore(k.create(2, 2))
          ignore(k.create(3, 3))
          ignore(k.receive_any(2, second, -1))
          ignore(k.receive_any(1, first, -1))
          let waiting = [first, second]
          let words = [0, 0]
          let sources = [-1, -1]
          let buffered : Array[Array[Int32]] = Array::makei(4, _ => [])
          for index, queue in [a, b] {
            let value = 41 + index
            if index == 0 {
              assert_eq(k.send_isr(queue, value), 0)
            } else {
              assert_eq(k.send(3, queue, value, 0), 0)
            }
            let mut delivered = false
            for receiver in 0..<2 {
              if (waiting[receiver] >> queue) % 2 == 1 {
                waiting[receiver] = 0
                words[receiver] = value
                sources[receiver] = queue
                delivered = true
                break
              }
            }
            if !delivered {
              buffered[queue].push(value)
            }
          }
          for i in 0..<2 {
            assert_eq(k.completion(i + 1), if waiting[i] == 0 { 0 } else { 1 })
            assert_eq(k.received_from(i + 1), sources[i])
            assert_eq(k.received(i + 1), words[i])
          }
          for q in 0..<4 {
            assert_eq(k.queue_size(q), buffered[q].length())
            for word in buffered[q] {
              assert_eq(k.receive(3, q, 0), 0)
              assert_eq(k.received(3), word)
            }
          }
        }
      }
    }
  }
}
