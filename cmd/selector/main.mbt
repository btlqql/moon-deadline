///|
// A control interrupt wins the wait. A second interrupt queues its sample.
fn main {
  let k = @rt.Kernel::new()
  guard k.create(1, 1) == 0 && k.queue(0, 1) == 0 && k.queue(1, 1) == 0 else {
    abort("setup failed")
  }
  guard k.receive_any(1, 3, 5) == 1 else { abort("expected a pending wait") }
  guard k.send_isr(1, 201) == 0 && k.send_isr(0, 101) == 0 else {
    abort("interrupt delivery failed")
  }
  guard k.completion(1) == 0 &&
    k.received_from(1) == 1 &&
    k.received(1) == 201 &&
    k.queue_size(0) == 1 else {
    abort("wrong first delivery")
  }
  println("control=201 pending=1")
  guard k.receive_any(1, 3, 0) == 0 &&
    k.received_from(1) == 0 &&
    k.received(1) == 101 &&
    k.queue_size(0) == 0 else {
    abort("buffered sample lost")
  }
  println("sample=101 pending=0")
}
